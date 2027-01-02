import unittest
from pathlib import Path
from fpga.host_nibbles import load_commands
from assemble import assemble
from bus_examples import i2c_write_read, spi

class AssemblerTests(unittest.TestCase):
    def test_baseline_encodings_preserved(self):
        self.assertEqual(assemble("drive 1,1\ndelay 1\nwait 0,1,12\nsample 0\nhalt"),
                         [0x100101,0x200001,0x31000c,0x400000,0])

    def test_full_depth_and_branch_encodings(self):
        image = assemble("jpin 0,0,last\njsample 1,last\njmp last\n"+"halt 1\n"*252+"last: halt\n")
        self.assertEqual(len(image),256)
        self.assertEqual(image[:3],[0x7000ff,0x7101ff,0x8000ff])
        self.assertEqual(image[-2:],[1,0])

    def test_invalid_rejected(self):
        for source in ("halt\n"*257,"jpin 8,0,0","jmp 1","jsample 2,0","halt 2"):
            with self.subTest(source=source[:20]), self.assertRaises(ValueError):
                assemble(source)

    def test_host_frame(self):
        self.assertEqual(load_commands([0x100300], 3), "0 4 0 3 1 1 0 0 3 0 0 2")
        self.assertEqual(load_commands([0]), "0 1 0 0 0 0 0 0 2")
        self.assertEqual(len(load_commands([0] * 256, 255).split()), 1797)
        for words, mask in (([], 0), ([0]*257, 0), ([1 << 24], 0), ([0], 256)):
            with self.assertRaises(ValueError):
                load_commands(words, mask)

    def test_examples_match_generator(self):
        examples = Path(__file__).parent / "examples"
        for name, source in (("spi_d6", spi(0xd6)),
                             ("i2c_reg_read", i2c_write_read(0x52, 0x19))):
            self.assertEqual((examples / (name + ".ew")).read_text(), source)

    def test_spi_format(self):
        for mode in range(4):
            for byte in range(256):
                self.assertEqual(len(assemble(spi(byte, mode))), 55)
        for byte, mode in ((-1, 0), (256, 0), (0, -1), (0, 4)):
            with self.assertRaises(ValueError):
                spi(byte, mode)

    def test_i2c_release_image_size(self):
        self.assertEqual(len(assemble(i2c_write_read(0x52, 0x19))), 202)
        self.assertEqual(len(assemble(i2c_write_read(0x52, 0x19, unrolled=True))), 242)


class DiagnosticTests(unittest.TestCase):
    def test_warnings_and_legacy_syntax(self):
        warnings = []
        words = assemble("é: count 1_0\nsample 0b1\ndelay 0o10\nloop é\nhalt", warnings=warnings)
        self.assertEqual(words, [0x50000a, 0x420000, 0x200008, 0x600000, 0])
        self.assertFalse(warnings)
        assemble("jmp 2\nhalt\nhalt", warnings=warnings)
        self.assertEqual(warnings, ["line 2: unreachable instruction: halt"])

    def test_cli_warnings_and_strict(self):
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            image = Path(folder) / "probe.ew"
            image.write_text("shiftout 0\nloop 0\nhalt\ndelay 4\nend:\n")
            cmd = [sys.executable, "-B", str(Path(__file__).with_name("assemble.py")), str(image)]
            normal = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(normal.stdout.split(), ["900000", "600000", "000000", "200004"])
            for message in ("cmd 9", "preceding count", "unreachable", "trailing label"):
                self.assertIn(message, normal.stderr)
            strict = subprocess.run(cmd + ["--strict"], capture_output=True, text=True)
            self.assertNotEqual(strict.returncode, 0)
            self.assertEqual(strict.stdout, "")


if __name__=="__main__":
    unittest.main()
