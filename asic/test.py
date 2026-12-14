"""Gate-compatible host-visible reset and reload smoke; no internal RTL names."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

@cocotb.test()
async def reset_and_reload(dut):
    dut.ena.value=1
    dut.rst_n.value=0
    dut.ui_in.value=0
    dut.uio_in.value=0
    cocotb.start_soon(Clock(dut.clk,84,unit="ns").start())
    req=0
    async def pause(n=1):
        for _ in range(n):
            await FallingEdge(dut.clk)
    async def nib(v):
        nonlocal req
        await pause()
        dut.ui_in.value=(req<<4)|v
        await Timer(16,unit="ns")
        req ^= 1
        dut.ui_in.value=(req<<4)|v
        for _ in range(24):
            await pause()
            if ((int(dut.uo_out.value)>>5)&1)==req: return
        raise AssertionError("missing host acknowledgment")
    async def status(expected):
        for _ in range(1024):
            await pause()
            v=int(dut.uo_out.value)
            if not v&16 and (v&15)==expected:
                assert int(dut.uio_oe.value)==0
                return
        raise AssertionError(f"missing completion status {expected}")
    async def reset():
        nonlocal req
        await pause()
        req=0
        dut.ui_in.value=0
        dut.rst_n.value=0
        await pause(6)
        assert int(dut.uio_oe.value)==0
        dut.rst_n.value=1
        await pause(4)
    async def image(lane):
        await nib(0)
        for w in (0x100000|(lane<<8)|lane, 0x20005a, 0):
            await nib(1)
            for n in f"{w:06x}": await nib(int(n,16))
        await nib(2)
        await nib(3)
        for _ in range(100):
            await pause()
            if int(dut.uio_oe.value)==lane:
                assert int(dut.uio_out.value)==lane
                return
        raise AssertionError("runtime-loaded drive not seen")
    await reset()
    await nib(3)
    await status(6)
    await image(1)
    await reset()  # Reset while old program is actively driving.
    await nib(3)
    await status(6)
    await image(2)
    await status(1)
