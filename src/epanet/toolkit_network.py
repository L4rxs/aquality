# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""A network opened only once in the EPANET toolkit: Monte Carlo of the confidence and roughness calibration."""

from __future__ import annotations

import ctypes
import os

import numpy as np

PSI_TO_MWC = 0.703070
DEMAND_MULTIPLIER = 4  # EN_DEMANDMULT, an option of EPANET that wntr does not expose


class ToolkitNetwork:
    """The network opened only once in the EPANET 2.2 toolkit (F24d, D-M2b-4).

    Before, each sample wrote the .inp, ran EPANET as a whole simulation process and read the
    complete binary with pandas (40 % of the time was writing and reading). Here each sample
    changes the roughness and the demand in memory and advances the hydraulics only up to the
    reference hour.
    """

    def __init__(self, inp_path: str, directory: str) -> None:
        from wntr.epanet import toolkit
        from wntr.epanet.util import EN

        self.EN = EN
        self.en = toolkit.ENepanet(version=2.2)
        self.en.ENopen(inp_path, os.path.join(directory, "mc.rpt"), os.path.join(directory, "mc.bin"))
        # Units of the file: with flows in US units the pressure comes out in psi
        self.pressure_factor = PSI_TO_MWC if self.en.ENgetflowunits() <= 4 else 1.0
        self.en.ENopenH()

    def junction_indices(self, names: list[str]) -> list[int]:
        return [self.en.ENgetnodeindex(n) for n in names]

    def pipe_indices(self, names: list[str]) -> list[int]:
        return [self.en.ENgetlinkindex(n) for n in names]

    def roughness(self, i: int) -> float:
        return float(self.en.ENgetlinkvalue(i, self.EN.ROUGHNESS))

    def set_roughness(self, i: int, v: float) -> None:
        self.en.ENsetlinkvalue(i, self.EN.ROUGHNESS, v)

    def demand(self, i: int) -> float:
        return float(self.en.ENgetnodevalue(i, self.EN.BASEDEMAND))

    def set_demand(self, i: int, v: float) -> None:
        self.en.ENsetnodevalue(i, self.EN.BASEDEMAND, v)

    def demand_multiplier(self) -> float:
        """What EPANET multiplies every demand by (all the categories of a node, unlike `set_demand`)."""
        value = ctypes.c_double()
        self._option("EN_getoption", ctypes.byref(value))
        return value.value

    def set_demand_multiplier(self, v: float) -> None:
        self._option("EN_setoption", ctypes.c_double(v))

    def _option(self, function: str, argument: object) -> None:
        code = getattr(self.en.ENlib, function)(self.en._project, DEMAND_MULTIPLIER, argument)
        if code:
            raise RuntimeError(f"EPANET {function}: error {code}")

    def run_block(self, junctions: list[int], until_s: int, hourly: bool = False) -> dict[int, np.ndarray]:
        """Hydraulics from 0 to ``until_s``; pressures (mwc) at that time or at each whole hour."""
        en, EN = self.en, self.EN
        en.ENinitH(0)
        en.errcodelist = []
        output: dict[int, np.ndarray] = {}
        while True:
            t = en.ENrunH()
            if t > until_s:
                break
            if (hourly and t % 3600 == 0) or t == until_s:
                output[t] = (
                    np.fromiter(
                        (en.ENgetnodevalue(i, EN.PRESSURE) for i in junctions), dtype=float, count=len(junctions)
                    )
                    * self.pressure_factor
                )
            if t >= until_s or en.ENnextH() <= 0:
                break
        return output

    def did_not_converge(self) -> bool:
        """If in the last ``run_block`` EPANET could not balance the network at some step."""
        return any("unbalanced" in notice for notice in self.en.errcodelist)

    def close(self) -> None:
        try:
            self.en.ENcloseH()
        finally:
            self.en.ENclose()
