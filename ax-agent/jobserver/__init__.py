"""Python job server skeleton (stream A, README recommendation). Not deployed.

Next (Vercel) puts a job; this server takes it, runs the ax-agent graph once (`run_pipeline`),
and writes job status and issue rows. Next only reads (D68). Short input edits go to /recalc.
"""
