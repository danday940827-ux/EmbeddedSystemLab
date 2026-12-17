import unittest
import contextlib
import io
from tcp_server import parse_message, receive


class BuildIdentityTest(unittest.TestCase):
    def test_text_receiver_prints_identity(self):
        class Connection:
            chunks = iter((b'BUILD,1,DEMO,LEFT,1.2-demo.1\n', b''))
            def recv(self, size):
                return next(self.chunks)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            receive(Connection())
        self.assertIn("BUILD_INFO: ('DEMO', 'LEFT', '1.2-demo.1')", output.getvalue())

    def test_profiles(self):
        for profile in ('DEV', 'DEMO'):
            for hand in ('LEFT', 'RIGHT'):
                self.assertEqual(parse_message(f'BUILD,1,{profile},{hand},1.2-demo.1\n'.encode()),
                                 ('build_info', (profile, hand, '1.2-demo.1')))

    def test_invalid_identity(self):
        for line in (b'BUILD,2,DEMO,LEFT,v1', b'BUILD,1,OTHER,LEFT,v1',
                     b'BUILD,1,DEMO,BOTH,v1', b'BUILD,1,DEMO,LEFT,',
                     b'BUILD,1,DEMO,LEFT,v 1', b'BUILD,1,DEMO,LEFT,v1,extra'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_message(line)
