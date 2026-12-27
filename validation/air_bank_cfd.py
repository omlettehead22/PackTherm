"""Air through a hexagonal bank of cans, resolved in 2D (OpenFOAM, laminar and time-dependent): h per row and pressure drop.

One transverse pitch, periodic top and bottom, N rows. Walls 1 K above the inlet air; constant properties.
"""

# ruff: noqa
import os, sys, math, subprocess, glob, json
import gmsh

NU = 1.6e-5
PR = 0.707
RHO = 1.18
CP = 1005.0
K = NU * RHO * CP / PR


def sh(cmd, cwd, log):
    acts = " ".join(
        f". {a};" for a in sorted(glob.glob(sys.prefix + "/etc/conda/activate.d/*.sh")) if "openfoam" in a.lower()
    )
    env = dict(os.environ)
    env["CONDA_PREFIX"] = sys.prefix
    env["PATH"] = sys.prefix + "/bin:" + env["PATH"]
    env["OMPI_ALLOW_RUN_AS_ROOT"] = "1"
    env["OMPI_ALLOW_RUN_AS_ROOT_CONFIRM"] = "1"
    with open(f"{cwd}/{log}", "w") as f:
        r = subprocess.run(["bash", "-c", acts + cmd], cwd=cwd, stdout=f, stderr=subprocess.STDOUT, env=env)
    if r.returncode:
        raise RuntimeError(cmd + "\n" + open(f"{cwd}/{log}").read()[-1800:])


def mesh(d, D, gap, N, h):
    P = D + gap
    SL = P * math.sqrt(3) / 2
    x0 = -1.6 * P
    x1 = (N - 1) * SL + 3.0 * P
    dz = 1e-3
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("b")
    o = gmsh.model.occ
    r = o.addRectangle(x0, 0, 0, x1 - x0, P)
    tools = []
    for i in range(N):
        for y in [P / 2] if i % 2 else [0, P]:
            tools.append((2, o.addDisk(i * SL, y, 0, D / 2, D / 2)))
    out, _ = o.cut([(2, r)], tools)
    o.synchronize()
    s = [t for _, t in out]
    e = 1e-7
    top = []
    bot = []
    walls = {i: [] for i in range(N)}
    other = []
    for _, c in gmsh.model.getEntities(1):
        x, y, z = gmsh.model.occ.getCenterOfMass(1, c)
        b = gmsh.model.getBoundingBox(1, c)
        if abs(b[1]) < 1e-5 and abs(b[4]) < 1e-5:
            bot.append((x, c))
        elif abs(b[1] - P) < 1e-5 and abs(b[4] - P) < 1e-5:
            top.append((x, c))
        elif abs(b[0] - b[3]) < 1e-5:
            other.append(c)
        else:
            walls[min(range(N), key=lambda i: abs(i * SL - (b[0] + b[3]) / 2))].append(c)
    bot.sort()
    top.sort()
    assert len(bot) == len(top)
    for (xa, a), (xb, b) in zip(top, bot):
        gmsh.model.mesh.setPeriodic(1, [a], [b], [1, 0, 0, 0, 0, 1, 0, P, 0, 0, 1, 0, 0, 0, 0, 1])
    f = gmsh.model.mesh.field
    w = [c for v in walls.values() for c in v]
    a = f.add("Distance")
    f.setNumbers(a, "CurvesList", w)
    f.setNumber(a, "Sampling", 400)
    t = f.add("Threshold")
    f.setNumber(t, "InField", a)
    for k, v in dict(SizeMin=h, SizeMax=8 * h, DistMin=1.2e-3, DistMax=12e-3).items():
        f.setNumber(t, k, v)
    f.setAsBackgroundMesh(t)
    for k in ("MeshSizeExtendFromBoundary", "MeshSizeFromPoints", "MeshSizeFromCurvature"):
        gmsh.option.setNumber("Mesh." + k, 0)
    gmsh.option.setNumber("Mesh.Algorithm", 8)
    gmsh.option.setNumber("Mesh.RecombineAll", 1)
    ext = gmsh.model.occ.extrude([(2, x) for x in s], 0, 0, dz, [1], recombine=True)
    gmsh.model.occ.synchronize()
    P_ = lambda dim, tags, name: gmsh.model.setPhysicalName(dim, gmsh.model.addPhysicalGroup(dim, tags), name)
    vols = [t for q, t in gmsh.model.getEntities(3)]
    g = {}
    for _, c in gmsh.model.getEntities(2):
        b = gmsh.model.getBoundingBox(2, c)
        L = lambda i, j: abs(b[i] - b[j]) < 1e-5
        if L(2, 5):
            n = "frontBack"
        elif L(1, 4) and abs(b[1]) < 1e-5:
            n = "bottom"
        elif L(1, 4) and abs(b[1] - P) < 1e-5:
            n = "top"
        elif L(0, 3):
            n = "inlet" if b[0] < 0 else "outlet"
        else:
            n = "row%d" % (min(range(N), key=lambda i: abs(i * SL - (b[0] + b[3]) / 2)) + 1)
        g.setdefault(n, []).append(c)
    for n, t_ in g.items():
        P_(2, t_, n)
    P_(3, vols, "air")
    gmsh.model.mesh.generate(3)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.write(d + "/m.msh")
    gmsh.finalize()
    return P, SL, dz


H = "FoamFile{version 2.0;format ascii;class %s;object %s;}\n"


def case(d, D, gap, N, U_gap, h, t_end, dt, procs=1):
    os.makedirs(d + "/system", exist_ok=True)
    os.makedirs(d + "/constant", exist_ok=True)
    os.makedirs(d + "/0", exist_ok=True)
    P, SL, dz = mesh(d, D, gap, N, h)
    Uin = U_gap * gap / P
    rows = [f"row{i + 1}" for i in range(N)]
    wr = lambda p, cls, t: open(f"{d}/{p}", "w").write(H % (cls, p.split("/")[-1]) + t)
    fo = "".join(
        f"q{i + 1}{{type surfaceFieldValue;libs (fieldFunctionObjects);regionType patch;name row{i + 1};operation areaNormalIntegrate;fields (grad(T));writeFields false;writeControl timeStep;writeInterval 20;log false;}}\n"
        for i in range(N)
    )
    wr(
        "system/controlDict",
        "dictionary",
        f"""application pimpleFoam;startFrom latestTime;startTime 0;stopAt endTime;endTime {t_end};deltaT {dt};adjustTimeStep yes;maxCo 0.9;maxDeltaT {dt};
writeControl adjustable;writeInterval {t_end / 4};purgeWrite 2;writeFormat binary;writePrecision 8;timePrecision 8;runTimeModifiable no;
functions{{sT{{type scalarTransport;libs (solverFunctionObjects);field T;D {NU / PR};nCorr 1;resetOnStartUp no;log no;}}
gT{{type grad;libs (fieldFunctionObjects);field T;executeControl timeStep;executeInterval 20;writeControl none;}}
{fo}
pin{{type surfaceFieldValue;libs (fieldFunctionObjects);regionType patch;name inlet;operation areaAverage;fields (p);writeFields false;writeControl timeStep;writeInterval 20;log false;}} }}""",
    )
    wr(
        "system/fvSchemes",
        "dictionary",
        "ddtSchemes{default backward;}gradSchemes{default Gauss linear;}divSchemes{default none;div(phi,U) Gauss linearUpwind grad(U);div(phi,T) Gauss limitedLinear 1;div((nuEff*dev2(T(grad(U))))) Gauss linear;}laplacianSchemes{default Gauss linear corrected;}interpolationSchemes{default linear;}snGradSchemes{default corrected;}",
    )
    wr(
        "system/fvSolution",
        "dictionary",
        'solvers{"p.*"{solver GAMG;smoother DICGaussSeidel;tolerance 1e-6;relTol 0.02;}pFinal{$p;relTol 0;tolerance 1e-6;}"(U|T).*"{solver PBiCGStab;preconditioner DILU;tolerance 1e-7;relTol 0.01;}}PIMPLE{nOuterCorrectors 1;nCorrectors 2;nNonOrthogonalCorrectors 1;}',
    )
    s = open(d + "/system/fvSolution").read().replace('"p.*"', "p")
    open(d + "/system/fvSolution", "w").write(s)
    wr("system/decomposeParDict", "dictionary", f"numberOfSubdomains {procs};method scotch;")
    wr("constant/transportProperties", "dictionary", f"transportModel Newtonian;nu {NU};")
    wr("constant/turbulenceProperties", "dictionary", "simulationType laminar;")
    cyc = '"(top|bottom)"{type cyclicAMI;value $internalField;}frontBack{type empty;}'
    wr(
        "0/U",
        "volVectorField",
        f'dimensions [0 1 -1 0 0 0 0];internalField uniform ({Uin} 0.02 0);boundaryField{{inlet{{type fixedValue;value uniform ({Uin} 0 0);}}outlet{{type inletOutlet;inletValue uniform (0 0 0);value $internalField;}}"row.*"{{type noSlip;}}{cyc}}}',
    )
    wr(
        "0/p",
        "volScalarField",
        f'dimensions [0 2 -2 0 0 0 0];internalField uniform 0;boundaryField{{inlet{{type zeroGradient;}}outlet{{type fixedValue;value uniform 0;}}"row.*"{{type zeroGradient;}}{cyc}}}',
    )
    wr(
        "0/T",
        "volScalarField",
        f'dimensions [0 0 0 1 0 0 0];internalField uniform 0;boundaryField{{inlet{{type fixedValue;value uniform 0;}}outlet{{type inletOutlet;inletValue uniform 0;value uniform 0;}}"row.*"{{type fixedValue;value uniform 1;}}{cyc}}}',
    )
    sh("gmshToFoam m.msh", d, "log.mesh")
    p = d + "/constant/polyMesh/boundary"
    b = open(p).read()
    import re

    def fix(m):
        n = m.group(1)
        body = m.group(2)
        nf = re.search(r"nFaces\s+(\d+);", body).group(1)
        sf = re.search(r"startFace\s+(\d+);", body).group(1)
        t = {
            "top": f"type cyclicAMI;neighbourPatch bottom;transform translational;separationVector (0 {-P} 0);matchTolerance 0.001;",
            "bottom": f"type cyclicAMI;neighbourPatch top;transform translational;separationVector (0 {P} 0);matchTolerance 0.001;",
            "frontBack": "type empty;",
        }.get(n, "type wall;" if n.startswith("row") else "type patch;")
        return f"{n}\n{{{t}nFaces {nf};startFace {sf};}}\n"

    b = re.sub(r"(\w+)\s*\{([^}]*nFaces[^}]*)\}", fix, b)
    open(p, "w").write(b)
    sh("checkMesh", d, "log.check")
    sh("decomposePar -force", d, "log.dec") if procs > 1 else None
    return dict(P=P, SL=SL, dz=dz, Uin=Uin, D=D, gap=gap, N=N, U_gap=U_gap, h=h)


def run(d, procs=1):
    sh(f"mpirun -np {procs} pimpleFoam -parallel" if procs > 1 else "pimpleFoam", d, "log.run")


def read(d, m, t_from):
    def ser(n):
        t = []
        v = []
        for f in sorted(glob.glob(f"{d}/postProcessing/{n}/*/surfaceFieldValue.dat")):
            for l in open(f):
                if l[0] != "#":
                    a = l.replace("(", "").replace(")", "").split()
                    t.append(float(a[0]))
                    v.append(float(a[1]))
        k = [x for x, y in zip(t, v) if x >= t_from]
        vv = [y for x, y in zip(t, v) if x >= t_from]
        half = len(vv) // 2
        return sum(vv) / len(vv), abs(sum(vv[:half]) / half - sum(vv[half:]) / (len(vv) - half))

    A = math.pi * m["D"] * m["dz"]
    mcp = RHO * m["Uin"] * m["P"] * m["dz"] * CP
    Tb = 0
    rows = []
    for i in range(m["N"]):
        q, dq = ser(f"q{i + 1}")
        Q = K * q
        Tm = Tb + Q / mcp / 2
        rows.append(dict(row=i + 1, h=Q / A / (1 - Tm), h_drift=K * dq / A / (1 - Tm), T_bulk=Tm))
        Tb += Q / mcp
    p, dp = ser("pin")
    return dict(
        rows=rows,
        dp_Pa=p * RHO,
        dp_drift=dp * RHO,
        Re=m["U_gap"] * m["D"] / NU,
        **{k: m[k] for k in ("D", "gap", "N", "U_gap", "h")},
    )
