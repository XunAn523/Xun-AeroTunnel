"""Quality flags for this particular OpenCFD v2412 tutorial. No accuracy claims."""
from math import fsum, isfinite
import re
from struct import iter_unpack


def flux_check(raw, expected):
    # Only the v2412 binary, little-endian 64-bit scalar format used by this case.
    header, _, boundary = raw.partition(b"boundaryField")
    if (b"LSB;label=32;scalar=64" not in header[:1024]
            or b"[0 3 -1 0 0 0 0]" not in header[:1024]):
        raise ValueError("Expected little-endian double volumetric phi")
    pattern = (rb"(?m)^    (\S+)\s+\{\s+type\s+calculated;\s+value\s+"
               rb"(?:nonuniform List<scalar>\s+(\d+)\s+\(|uniform 0;)")
    flux = {}
    incoming = []
    for m in re.finditer(pattern, boundary):
        name = m[1].decode("ascii")
        if name in flux:
            raise ValueError("Duplicate flux patch " + name)
        n = int(m[2] or b"0")
        end = m.end() + n * 8
        if m[2] and boundary[end:end+1] != b")":
            raise ValueError("Unexpected phi length for " + name)
        values = [v for v, in iter_unpack("<d", boundary[m.end():end])]
        if not all(map(isfinite, values)):
            raise ValueError("Invalid phi for " + name)
        incoming.extend(-v for v in values if v < 0)
        flux[name] = fsum(values)
    if len(flux) != expected or flux.get("inlet", 0) >= 0 or flux.get("outlet", 0) <= 0:
        raise ValueError("Incomplete patch coverage or unexpected flow direction")
    net = fsum(flux.values())
    return dict(patches=len(flux), inlet_m3_s=flux["inlet"], outlet_m3_s=flux["outlet"],
                net_m3_s=net, relative_imbalance=abs(net)/fsum(incoming))


def assess(summary, mesh_log, phi):
    keys = ("Cd", "Cl", "Cl(f)", "Cl(r)")
    stable = {k: abs(summary[k]["drift"]) <= (0.001 if k == "Cd" else 0.003)
              and summary[k]["sd"] <= (0.002 if k == "Cd" else 0.005) for k in keys}
    residuals = {k: summary["median_initial_residuals"][k] < (1e-4 if k == "p" else 1e-5)
                 for k in ("Ux", "Uy", "Uz", "p", "k", "omega")}
    patches = int(re.search(r"boundary patches:\s+(\d+)", mesh_log)[1])
    skew = float(re.search(r"Max skewness = ([\d.]+)", mesh_log)[1])
    nonortho = float(re.search(r"non-orthogonality Max:\s+([\d.]+)", mesh_log)[1])
    return dict(case=summary["case"], usage="tutorial_only", standard_mesh_ok="Mesh OK." in mesh_log,
                max_skewness=skew, max_nonorthogonality_deg=nonortho,
                load_window_pass=stable, initial_residual_pass=residuals,
                flux_step_500=flux_check(phi, patches), flux_steps_401_500="not_sampled_each_step",
                experimental_validation="not_performed", grid_independence="not_performed")
