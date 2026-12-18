# Command-line interface overview

The `annotater` command runs the same scientific core as the web
application without a browser or session. It supports the four operations
(`overlap`, `contains`, `within`, `closest`), both engines (`bedtools` and
`polars-bio`), coordinate-system declarations, feature filtering,
strand-aware matching, `min_overlap`, bundled or custom chromosome
normalization, custom query column mapping, CSV/TSV/XLSX/VCF export, and
an optional versioned provenance record.

## Web interface or command line?

| | Web application | Command-line interface |
|---|---|---|
| Best for | interactive upload, preview, exploration, downloads | scripts, pipelines, batch-like orchestration, reproducibility records |
| Engine choice | sidebar; defaults to **Bedtools** | required `--engine {bedtools,polars-bio}`; **no default, no fallback** |
| Scientific result | canonical result frame and exports | identical canonical result frame and exports for the same engine (parity is test-enforced) |
| Diagnostics | in the page | stderr only; results go to the output file or stdout (with `--output -`) |
| Provenance | page caption and API metadata | optional explicit `--provenance FILE` JSON record |

Both interfaces call the shared execution layer, so the same inputs,
options and engine produce the same canonical result. Presentation
details (page captions, elapsed time, HTTP headers) are not part of
scientific parity.

## Installation

**No AnnotateR package is published on PyPI.** A PyPI release and its
**distribution name and version** are an open maintainer release-identity
decision. The name `annotater` is currently occupied on PyPI by an
unrelated project, so `pip install annotater`, `pipx install annotater`
and `uv tool install annotater` would **not** install AnnotateR — do not
use them. Until AnnotateR itself has a published release, build the wheel
from the repository and install that local wheel:

```bash
uv build
python -m venv .venv-cli
.venv-cli/bin/python -m pip install dist/annotater-*.whl
.venv-cli/bin/annotater --version
```

`pipx` works with the same local wheel in an isolated environment:

```bash
uv build
pipx install ./dist/annotater-*.whl
```

Once a release exists under its final distribution name, install it in an
isolated environment (`pipx` / `uv tool` recommended, because
AnnotateR's dependencies are exact-pinned) using that release's documented
distribution name.

The **base install** contains the CLI and the scientific runtime only
(`pandas`, `numpy`, `polars`, `polars-bio`, `pybedtools`, `openpyxl`).
The web application stack lives in the optional `app` extra and is not
needed for CLI use; it can be added to an existing environment with:

```bash
.venv-cli/bin/python -m pip install "$(ls dist/annotater-*.whl)[app]"
```

### External requirements

- **`bedtools` binary**: required only when `--engine bedtools` runs. It
  is an external runtime dependency resolved from `PATH` at execution
  time, not during import; the version output is recorded in the
  provenance record when that engine runs. The Polars-Bio engine needs no
  external binary.
- **Python 3.12** is the only verified and supported runtime. The
  package's `requires-python` is `>=3.12,<3.15`, but 3.13 and 3.14 are
  not verified and are not claimed in the published classifiers. See the
  [verified compatibility matrix](compatibility.md).

## Quick start

Run this example from the repository root after installing the wheel.
It uses the bundled example files and prints the matched rows as TSV to
stdout (so no file is written):

<!-- cli-stdout-example: quickstart -->
```bash
annotater annotate \
  --query data/examples/example_coordinates.bed \
  --annotation data/examples/example_annotations.gff3 \
  --engine polars-bio \
  --filter matched \
  --output - \
  --output-format tsv
```
<!-- cli-stdout-expected: quickstart -->
```text
coord_chr	coord_start	coord_end	coord_strand	coord_name	coord_score	annot_chr	annot_start	annot_end	annot_strand	annot_source	annot_feature	annot_score	annot_frame	annot_attributes	annot_ID	annot_Name	annot_gene_id	annot_gene_name	annot_transcript_id	annot_gene_type	annot_gene_biotype	annot_Parent	has_overlap
chr1	100000	100500	+	region1	100	chr1	49999	150000	+	RefSeq	gene	.	.	ID=gene:ENSG001;Name=GENE1;biotype=protein_coding	gene:ENSG001	GENE1							True
chr2	150000	151000	-	region3	150	chr2	99999	200000	-	RefSeq	gene	.	.	ID=gene:ENSG002;Name=GENE2;biotype=protein_coding	gene:ENSG002	GENE2							True
chrX	50000	52000	+	regionX	250	chrX	39999	60000	+	RefSeq	gene	.	.	ID=gene:ENSG003;Name=GENEX;biotype=protein_coding	gene:ENSG003	GENEX							True
```
<!-- /cli-stdout-example -->

The existing [Examples](../examples/bed-vs-gff3.md) pages explain the
scientific meaning of these rows (canonical 0-based half-open
coordinates, default `gene` feature filter, left join). For a file
output with a provenance record, see
[Provenance record](provenance.md#example-run-record):

```bash
annotater annotate \
  --query data/examples/example_coordinates.bed \
  --annotation data/examples/example_annotations.gff3 \
  --engine bedtools \
  --output result.tsv \
  --provenance run.json
```

Use the other engine with the same arguments by changing only
`--engine bedtools` to `--engine polars-bio`; both are contractually
equivalent and require the engine to be named explicitly.

## Scope

The CLI is a terminal interface to the existing scientific execution
layer. It does **not** add batch processing, stdin input, gzip input,
input-format override, interactive prompts, gene-list output, an
annotation-side column mapping format, or any engine fallback. Unknown
options and unsupported combinations fail with exit status 2 rather than
being silently ignored. See [Command reference](command-reference.md) for
the exact grammar and behavior, and the [Limitations page](../limitations.md)
for scientific scope limits shared with the web application.

## Where to go next

- [CLI command reference](command-reference.md) — exact grammar, flags,
  defaults, streams, exit codes and output safety.
- [Provenance record](provenance.md) — `--provenance` record, schema,
  digests, null semantics and the two-file publication/rollback contract.
- [Verified compatibility matrix](compatibility.md) — verified platforms,
  Python version and engines with executed evidence.
- [Choosing an annotation engine](../using/engines.md),
  [Coordinate systems](../preparing-your-data/coordinate-systems.md),
  [Chromosome identifiers and genome assemblies](../preparing-your-data/chromosome-identifiers.md),
  and [Downloading and exporting results](../results/export.md) — the
  shared scientific semantics.
