# Quick start

Get from files to results in about five minutes.

> **Prefer the command line?** The `annotater` CLI runs the same
> scientific core without a browser. See the
> [CLI overview and quick start](../cli/overview.md) and the
> [CLI command reference](../cli/command-reference.md). No AnnotateR
> package is published on PyPI, and the name `annotater` there is
> currently occupied by an unrelated project, so `pip install annotater`
> would not install AnnotateR; PyPI publication is not authorized — install
> from the repository or the wheel/sdist release artifacts attached to the
> GitHub Release.

## Step 0 — Get the app running

If AnnotateR is not already open in your browser, run the published
v0.1.1 Docker image (React web interface and FastAPI backend) and open
<http://localhost:8000> (health: <http://localhost:8000/health>):

```bash
docker pull ghcr.io/pyrevo/annotater:0.1.1
docker run --rm -p 8000:8000 ghcr.io/pyrevo/annotater:0.1.1
```

The published image does not include the `annotater` CLI. Developers who
need to install and run the code should follow
[QUICKSTART.md](https://github.com/pyrevo/annotater/blob/main/QUICKSTART.md)
in the repository instead. If you already have the app open (locally or
as a deployed service), skip to Step 1.

## Step 1 — Upload two example files

Download the bundled example files from the repository:

- Query:
  [example_coordinates.bed](https://github.com/pyrevo/annotater/raw/v0.1.1/data/examples/example_coordinates.bed)
- Annotation:
  [example_annotations.gff3](https://github.com/pyrevo/annotater/raw/v0.1.1/data/examples/example_annotations.gff3)

In the app, use the two uploaders in the **1. Upload** section:

1. **Query coordinates** → choose `example_coordinates.bed`
2. **Annotation features** → choose `example_annotations.gff3`

Each file shows a preview below its uploader (first rows, detected
format, row count) so you can verify AnnotateR understood it.

![AnnotateR v0.1.0 Upload section with example_coordinates.bed as the query and example_annotations.gff3 as the annotation, both parsed with row counts, and the default Overlap operation and left join ready to run](../assets/screenshots/upload.png)

## Step 2 — Choose the operation (or accept the default)

In the sidebar, the default **Operation** is **Overlap** with
**Keep all query rows (left join)** — leave both as they are for the
first run. Note the **Filter by feature type** box: by default it
contains `gene` only, so this first run annotates against gene features
only. The full sidebar tour, including the collapsed **Advanced
options** group, is in [Configuring the analysis](../using/configuring.md).

## Step 3 — Run

Click **Run annotation**. The results section appears below the
uploaders with a provenance caption (engine · operation · join), four
metrics, and the result table.

## Step 4 — Look at the results

For these example files with the default settings, six query regions
are annotated against the gene features: three regions match a gene
(`region1`, `region3`, `regionX`) and three do not (`region2`,
`region4`, `regionY`). With the left join, all six query regions appear
in the table — unmatched ones once, with every `annot_*` column
missing and `has_overlap=False`.

![AnnotateR v0.1.0 Results view for the example run: the Bedtools provenance badge, four metrics (6 query intervals, 6 result rows, 50% matched coverage, 3 unmatched loci), and the result table with three matched and three unmatched query regions](../assets/screenshots/results.png)

A complete walkthrough of this exact run — including changing the
feature filter to also include exons — is
[Example 1: BED query against GFF3 annotations](../examples/bed-vs-gff3.md).

## Step 5 — Download

In the **Download results** section, choose **CSV** (or TSV / Excel) to
download exactly the rows currently shown. See
[Downloading and exporting results](../results/export.md) for file
naming and the VCF export.

## Where to go next

- [The AnnotateR workflow](workflow.md) — what happens between upload
  and results.
- [Choosing an operation](../operations/choosing-an-operation.md) — the
  decision aid for overlap / min_overlap / contains / within / closest.
- [Troubleshooting](../troubleshooting.md) — if nothing matches, start
  here.
