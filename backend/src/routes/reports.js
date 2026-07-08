import { Router } from "express";
import { db } from "../index.js";

const router = Router();

// ─── POST /api/reports/generate — รวม raw output ทุก tool เป็น report ──
router.post("/generate", async (req, res) => {
  const { scanId } = req.body;
  if (!scanId) return res.status(400).json({ error: "scanId required" });

  try {
    const { rows: [scan] } = await db.query("SELECT * FROM scans WHERE id=$1", [scanId]);
    if (!scan) return res.status(404).json({ error: "scan not found" });

    const { rows: outputs } = await db.query(
      "SELECT * FROM scan_outputs WHERE scan_id=$1 ORDER BY created_at ASC",
      [scanId]
    );

    // report = แค่รวม raw output แต่ละ tool เข้าด้วยกัน ไม่มีการวิเคราะห์เพิ่ม
    const reportData = {
      project_name: scan.project_name,
      targets: scan.targets,
      scan_type: scan.scan_type,
      generated_at: new Date().toISOString(),
      sections: outputs.map(o => ({
        tool: o.tool,
        target: o.target,
        output: o.raw_output,
        ran_at: o.created_at,
      })),
    };

    const { rows: [report] } = await db.query(
      `INSERT INTO reports (scan_id, content, generated_at)
       VALUES ($1, $2, NOW())
       ON CONFLICT (scan_id) DO UPDATE SET content=$2, generated_at=NOW()
       RETURNING *`,
      [scanId, JSON.stringify(reportData)]
    );
    console.log(`[db] reports UPSERT scan=${scanId} id=${report.id} sections=${reportData.sections.length}`);

    res.json({ report: reportData, reportId: report.id });

  } catch (err) {
    console.error("[report] error:", err);
    res.status(500).json({ error: "Failed to generate report", details: err.message });
  }
});

// ─── GET /api/reports/:scanId ─────────────────────────────
router.get("/:scanId", async (req, res) => {
  try {
    const { rows: [report] } = await db.query(
      "SELECT * FROM reports WHERE scan_id=$1",
      [req.params.scanId]
    );
    if (!report) return res.status(404).json({ error: "report not found" });
    const content = typeof report.content === "string" ? JSON.parse(report.content) : report.content;
    res.json({ ...report, content });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

export default router;
