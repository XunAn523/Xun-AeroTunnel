from pathlib import Path
p=Path('src/petsc4foam/src/petsc4Foam/solvers/petscSolver.C')
s=p.read_text()
if '// XunAeroTunnel shared faces' in s:raise SystemExit(0)
for c in 'AB':
    orig=f'for (PetscInt i = 0; i < {c}tot; i++) ctx.{c}perm[{c}indices[i]] = i;'
    new=f'''// XunAeroTunnel shared faces: duplicate (row,column) entries occupy one PETSc CSR slot.
    for (PetscInt i = 0, slot = -1; i < {c}tot; ++i) {{
      if (i == 0 || {c}i[i] != {c}i[i-1] || {c}j[i] != {c}j[i-1]) ++slot;
      ctx.{c}perm[{c}indices[i]] = slot;
    }}'''
    assert s.count(orig)==1
    s=s.replace(orig,new)
mark='  // Assign values to A, B by leveraging the permutation arrays'
assert s.count(mark)==1
s=s.replace(mark,'''  // Add all face contributions after compression (arrays are overwritten each solve).
  MatInfo localInfo;
  PetscCall(MatGetInfo(A, MAT_LOCAL, &localInfo));
  std::fill_n(Aa, static_cast<PetscInt>(localInfo.nz_used), 0.0);
  if (B) {
    PetscCall(MatGetInfo(B, MAT_LOCAL, &localInfo));
    std::fill_n(Ba, static_cast<PetscInt>(localInfo.nz_used), 0.0);
  }
'''+mark)
assert s.count('Aa[Aperm[Annz++]]')==4 and s.count('Ba[Bperm[Bnnz++]]')==1
import re
s=re.sub(r'([AB]a\[[AB]perm\[[AB]nnz\+\+\]\]) += ',r'\1 += ',s)
assert s.count('nnz++]] += ')==5
p.write_text(s)
