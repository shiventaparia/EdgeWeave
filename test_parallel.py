import unittest
from assemble import assemble
from parallel_bus import parallel


class ParallelTests(unittest.TestCase):
    def test_all_uart_bytes_and_boundaries(self):
        for uart in range(256):
            source = parallel(uart, uart * 0x0101010101, uart * 0x01010101)
            self.assertLessEqual(len(assemble(source)), 256)
        for args in [(-1,0,0),(256,0,0),(0,-1,0),(0,1<<40,0),(0,0,-1),(0,0,1<<32)]:
            with self.assertRaises(ValueError):
                parallel(*args)

    def test_independent_wire_decode(self):
        for uart, request in ((0, 0), (0xff, 0xffffffffff), (0x33, 0x120034FF80)):
            words = assemble(parallel(uart, request))
            trace, out = [], None
            for w in words:
                op = w >> 20
                if op == 0:
                    break
                if op == 1:
                    out = w & 255
                trace.extend([out] * ((w & 65535) if op==2 else 1))
            self.assertEqual(len(trace), 1248)
            self.assertEqual([v>>4 & 1 for v in trace[156:1144:104]],
                             [0]+[(uart>>i)&1 for i in range(8)]+[1])
            bits = [b&1 for a,b in zip(trace,trace[1:]) if not a&4 and b&4]
            self.assertEqual(bits,[(request>>i)&1 for i in reversed(range(40))])
