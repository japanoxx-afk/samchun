"""Run the original lobby user-list consumer (42c610) on the server's 0x79 packets.

Up to 1.3.62 the server marked present users with action 1 (= remove), so the
native list (828a68) stayed empty and the lobby "유저" panel showed nobody.
"""
from pathlib import Path
import struct, sys, unittest
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_ESP, UC_X86_REG_EAX, UC_X86_REG_EIP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server'))
from compat_server import World, packet
from test_compat_native import GAME

HEAD, MY_ID, HEAP, STOP = 0x828a68, 0x837ca8, 0xb20000, 0xb70000

class Peer:
    def __init__(self, uid, name, channel=1):
        self.uid, self.name, self.channel, self.sent = uid, name, channel, []
    def send(self, op, body=b''):
        self.sent.append(packet(op, body))

class Native:
    def __init__(self, my_id):
        pe = pefile.PE(str(GAME)); u = self.u = Uc(UC_ARCH_X86, UC_MODE_32)
        u.mem_map(0x400000, 0x800000); u.mem_write(0x400000, pe.get_memory_mapped_image())
        u.mem_write(MY_ID, struct.pack('<I', my_id)); u.mem_write(HEAD, bytes(4))
        self.heap = HEAP
        iat = {struct.unpack('<I', u.mem_read(a, 4))[0] for a in (0x682178, 0x68217c)}
        def ret(value, pop):
            esp = u.reg_read(UC_X86_REG_ESP); addr = struct.unpack('<I', u.mem_read(esp, 4))[0]
            u.reg_write(UC_X86_REG_ESP, esp+4+pop); u.reg_write(UC_X86_REG_EAX, value); u.reg_write(UC_X86_REG_EIP, addr)
        def hook(uc, a, size, user):
            if a == 0x56d4c0:                 # operator new (cdecl)
                self.heap += 0x40; ret(self.heap, 0)
            elif a == 0x56d630 or a == 0x56d4f0:   # delete
                ret(0, 0)
        u.hook_add(UC_HOOK_CODE, hook, begin=0x56d000, end=0x56e000)
        # Enter/LeaveCriticalSection: point the two imports at a "ret 4" stub.
        u.mem_write(0xb60000, b'\xc2\x04\x00')
        for slot in (0x682178, 0x68217c):
            u.mem_write(slot, struct.pack('<I', 0xb60000))
    def feed(self, frame):
        u = self.u
        u.mem_write(0xb10000, frame)
        u.mem_write(0xb00000, struct.pack('<II', STOP, 0xb10000)); u.reg_write(UC_X86_REG_ESP, 0xb00000)
        u.emu_start(0x42c610, STOP, count=20000)
    def names(self):
        out, node = [], struct.unpack('<I', self.u.mem_read(HEAD, 4))[0]
        while node and len(out) < 50:
            out.append(bytes(self.u.mem_read(node+0x12, 16)).split(b'\0')[0].decode('cp949'))
            node = struct.unpack('<I', self.u.mem_read(node+0x2b, 4))[0]
        return out

@unittest.skipUnless(GAME.is_file(), 'original 3kd2.exe not available')
class LobbyUsers(unittest.TestCase):
    def world(self):
        w = World.__new__(World); w.clients = set(); return w
    def test_list_arrival_departure(self):
        w = self.world(); a, b, c = Peer(2, 'TesterA'), Peer(3, 'TesterB'), Peer(4, 'Other', channel=2)
        w.clients |= {a, b, c}
        native = Native(a.uid)
        w.users(a)
        for frame in a.sent: native.feed(frame)
        self.assertEqual(sorted(native.names()), ['TesterA', 'TesterB'])
        a.sent.clear(); d = Peer(5, 'TesterD'); w.clients.add(d); w.announce(d, 0)
        self.assertEqual(len(a.sent), 1); self.assertFalse(d.sent); self.assertFalse(c.sent)
        native.feed(a.sent[0]); self.assertEqual(sorted(native.names()), ['TesterA', 'TesterB', 'TesterD'])
        a.sent.clear(); w.announce(b, 1); native.feed(a.sent[0])
        self.assertEqual(sorted(native.names()), ['TesterA', 'TesterD'])
    def test_old_action_code_left_the_list_empty(self):
        a, b = Peer(2, 'TesterA'), Peer(3, 'TesterB'); native = Native(a.uid)
        native.feed(packet(0x79, struct.pack('<I', 1)+World.user_record(b, a, 1)))
        self.assertEqual(native.names(), [])

if __name__ == '__main__':
    unittest.main()
