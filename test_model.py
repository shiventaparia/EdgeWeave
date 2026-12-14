import unittest
from model import Engine, uart_tx, spi_mode0, i2c_ack_probe, pulse_message

class Tests(unittest.TestCase):
    def test_uart_8n1(self):
        e = Engine(uart_tx(0xA6, 8)).run()
        self.assertEqual([x[0] for x in e.trace[:-1]], list(range(0,80,8)))
        self.assertEqual([x[3] for x in e.trace[:-1]], [0,0,1,1,0,0,1,0,1,1])
    def test_spi_mode0_samples(self):
        e = Engine(spi_mode0(0xA6)).run()
        prev = 0
        sampled = []
        for _,_,oe,out in e.trace:
            if oe & 2 and out & 2 and not prev & 2:
                self.assertFalse(out & 4)
                sampled.append(out & 1)
            prev = out
        self.assertEqual(sampled, [1,0,1,0,0,1,1,0])
    def test_i2c_stretch_and_ack(self):
        e = Engine(i2c_ack_probe(), od=3).run(lambda t: 3 if t < 7 else 1)
        self.assertEqual(e.samples,[0])
        self.assertEqual(e.trace[-2][0],9)
        self.assertEqual(e.oe,0)
    def test_i2c_stuck_clock(self):
        e = Engine(i2c_ack_probe(), od=3).run(lambda _:2)
        self.assertEqual((e.tick,e.oe,e.release_reason),(14,0,"pin_timeout"))
    def test_illegal_open_drain_high(self):
        e = Engine((("drive", 1, 1, 1),),od=1).run()
        self.assertEqual((e.oe,e.release_reason),(0,"illegal_open_drain_high"))
    def test_cutoff_independent_of_blocking_wait(self):
        e = Engine(i2c_ack_probe(), od=3).run(lambda _:2,limit=4)
        self.assertEqual((e.tick,e.oe,e.release_reason),(4,0,"watchdog"))
    def test_unseen_waveform_same_engine(self):
        e = Engine(pulse_message([3,7,4])).run()
        edges = e.trace[:-1]
        self.assertEqual([b[0]-a[0] for a,b in zip(edges[::2],edges[1::2])], [3,7,4])

if __name__ == "__main__":
    unittest.main()
