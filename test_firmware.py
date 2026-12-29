from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from assemble import assemble
from bus_examples import i2c_write_read, spi
from fpga import rom
from peripherals import pixel, sensor, target
import sensor_rom
from stream import spi_stream

ROOT = Path(__file__).resolve().parent


class FirmwareTests(unittest.TestCase):
    def test_examples(self):
        for name, program in (("spi_d6", spi(0xd6)), ("spi_stream16", spi_stream(16)),
                              ("i2c_reg_read", i2c_write_read(0x52, 0x19))):
            self.assertEqual(program, (ROOT / f"examples/{name}.ew").read_text(encoding="utf8"))
        for mode in range(4):
            self.assertLessEqual(len(assemble(spi(0, mode))), 256)
        with self.assertRaises(ValueError):
            spi(256)
        with self.assertRaises(ValueError):
            spi(0, 4)

    def test_rom_overflow_guard(self):
        with TemporaryDirectory() as folder, patch.object(rom, "assemble", return_value=[0] * 256):
            with self.assertRaisesRegex(ValueError, "ROM overflow"):
                rom.generate(Path(folder) / "commands.mem")

    def test_peripherals(self):
        self.assertEqual([len(assemble(f())) for f in (sensor, pixel, target)], [103, 101, 61])
        self.assertNotEqual(pixel(0), pixel(0xffffff))
        with self.assertRaises(ValueError):
            pixel(1 << 24)

    def test_loader_roms(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "commands.mem"
            rom.generate(path)
            commands = [int(n, 16) for n in path.read_text().split()]
            self.assertEqual(len(commands), 1024)
            self.assertEqual(commands.count(0x13), 3)
            self.assertEqual(commands[-1], 0)
            sensor_rom.generate(path)
            data = path.read_text().split()
            self.assertEqual(len(data), sensor_rom.COMMANDS)
            self.assertEqual(data[-2:], ["2", "3"])
            self.assertIn(f"COMMANDS = 10'd{len(data)};", (ROOT / "fpga/sensor.v").read_text())
            with patch.object(sensor_rom, "sensor", return_value="halt"):
                with self.assertRaisesRegex(ValueError, "expected 724"):
                    sensor_rom.generate(path)
