import plistlib
import socket
import threading
import unittest
from collections import deque
from unittest.mock import Mock

import numpy as np

from ap2 import audio
from ap2.group import AirPlay2Group
from ap2.session import AirPlay2Session


class ScriptedSocket:
    def __init__(self, *reads):
        self.reads = deque(reads)
        self.sent = []
        self.timeout = 10.0
        self.closed = False

    def getsockname(self):
        return ("192.0.2.2", 12345)

    def gettimeout(self):
        return self.timeout

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, _count):
        result = self.reads.popleft()
        if isinstance(result, BaseException):
            raise result
        return result

    def shutdown(self, _how):
        pass

    def close(self):
        self.closed = True


class SessionCleanupTests(unittest.TestCase):
    def make_session(self, *reads):
        session = AirPlay2Session("192.0.2.1")
        sock = ScriptedSocket(*reads)
        session.conn.sock = sock
        return session, sock

    def test_teardown_sends_empty_binary_dictionary_and_closes_once(self):
        session, sock = self.make_session(b"RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n")
        session._session_setup_attempted = True
        session._sock_audio = Mock()
        session._sock_control = Mock()
        session._sock_timing = Mock()
        session._event_sock = Mock()

        self.assertIs(session.teardown(), True)
        self.assertIs(session.teardown(), True)
        self.assertTrue(session._stop.is_set())
        self.assertTrue(sock.closed)
        self.assertIsNone(session.conn.sock)
        self.assertEqual(len(sock.sent), 1)
        headers, payload = sock.sent[0].split(b"\r\n\r\n", 1)
        self.assertTrue(headers.startswith(b"TEARDOWN rtsp://"))
        self.assertIn(b"Content-Type: application/x-apple-binary-plist", headers)
        self.assertIn(f"Content-Length: {len(payload)}".encode(), headers)
        self.assertTrue(payload.startswith(b"bplist00"))
        self.assertEqual(plistlib.loads(payload), {})
        for channel in (session._sock_audio, session._sock_control,
                        session._sock_timing, session._event_sock):
            channel.close.assert_called_once_with()

    def test_late_feedback_cannot_confirm_teardown(self):
        feedback = b"RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n"
        for teardown_response in (b"RTSP/1.0 488 Error\r\nCSeq:2\r\n\r\n",
                                  b"RTSP/1.0 200 OK\r\nCSeq: 3\r\n\r\n",
                                  b"RTSP/1.0 200 OK\r\n\r\n",
                                  b""):
            with self.subTest(teardown_response=teardown_response):
                session, sock = self.make_session(socket.timeout(), feedback + teardown_response, b"")
                session._session_setup_attempted = True
                session.feedback()

                self.assertIs(session.teardown(), False)
                self.assertTrue(sock.closed)
                self.assertEqual(len(sock.sent), 2)
                self.assertTrue(sock.sent[0].startswith(b"POST /feedback"))
                self.assertIn(b"CSeq: 2\r\n", sock.sent[1])

    def test_matching_teardown_after_delayed_feedback_confirms_release(self):
        session, sock = self.make_session(
            socket.timeout(),
            b"RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\nRTSP/1.0 204 Released\r\nCSeq:2\r\n\r\n")
        session._session_setup_attempted = True
        session.feedback()

        self.assertIs(session.teardown(), True)
        self.assertTrue(sock.closed)

    def test_release_waits_a_bounded_time_for_in_flight_request(self):
        session, sock = self.make_session()
        entered_receive = threading.Event()
        unblock_receive = threading.Event()

        def receive(_count):
            entered_receive.set()
            if not unblock_receive.wait(2.0):
                raise TimeoutError("test timed out waiting to release feedback")
            return b"RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n"

        sock.recv = receive
        feedback_thread = threading.Thread(target=session.feedback)
        feedback_thread.start()
        try:
            self.assertTrue(entered_receive.wait(2.0))
            with self.assertRaises(TimeoutError):
                session.conn.request("TEARDOWN", "/session", timeout=0.02, require_cseq=True)
            self.assertEqual(len(sock.sent), 1)
        finally:
            unblock_receive.set()
            feedback_thread.join(2.0)
        self.assertFalse(feedback_thread.is_alive())

    def test_no_teardown_for_pair_only_and_no_keepalive_after_close(self):
        session, sock = self.make_session()

        self.assertIsNone(session.teardown())
        self.assertTrue(sock.closed)
        session.feedback()
        self.assertEqual(sock.sent, [])

    def test_missing_socket_after_setup_is_unconfirmed(self):
        session = AirPlay2Session("192.0.2.1")
        session._session_setup_attempted = True

        self.assertIs(session.teardown(), False)
        self.assertIs(session.teardown(), False)

    def test_group_attempts_all_releases_in_parallel_before_reporting_failure(self):
        group = AirPlay2Group([{"host": f"192.0.2.{number}"} for number in range(1, 4)])
        rendezvous = threading.Barrier(3, timeout=2.0)

        def release(result):
            rendezvous.wait()
            return result

        for member, result in zip(group.members, (True, None, False)):
            member.session.teardown = Mock(side_effect=lambda result=result: release(result))

        with self.assertLogs("ap2.group", level="INFO") as messages:
            with self.assertRaisesRegex(RuntimeError, "1 台音箱未确认"):
                group.teardown_all()
        self.assertEqual(messages.output, [
            "INFO:ap2.group:AirPlay session release: confirmed=1 unconfirmed=1"])
        for member in group.members:
            member.session.teardown.assert_called_once_with()

    def test_stopping_after_pairing_skips_setup_and_later_members(self):
        stop = threading.Event()
        group = AirPlay2Group([{"host": f"192.0.2.{number}"} for number in range(1, 3)])
        first, second = (member.session for member in group.members)
        first.pair_transient = Mock(side_effect=stop.set)
        first.setup = Mock()
        second.pair_transient = Mock()

        group.setup_all(stop)

        first.pair_transient.assert_called_once_with()
        first.setup.assert_not_called()
        second.pair_transient.assert_not_called()

    def test_stop_from_provider_sends_no_rtp(self):
        stop = threading.Event()
        group = AirPlay2Group([{"host": "192.0.2.1"}], codec="pcm")
        group._start_sync_threads = Mock()
        member = group.members[0]
        member.cipher = Mock()
        member.session._sock_audio = Mock()

        def provider():
            stop.set()
            return np.ones(audio.FRAMES_PER_PACKET * audio.CHANNELS, dtype=np.int16)

        result = group.stream_live(provider, stop)

        self.assertEqual(result["packets"], 0)
        member.session._sock_audio.sendto.assert_not_called()
