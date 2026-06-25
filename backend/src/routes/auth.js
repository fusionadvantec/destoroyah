import { Router } from "express";
import { db } from "../index.js";
import { randomUUID, createHash } from "crypto";

const router = Router();
const hash = (pw) => createHash("sha256").update(pw).digest("hex");

router.post("/login", async (req, res) => {
  const { email, password } = req.body;
  if (!email || !password) return res.status(400).json({ error: "Missing email or password" });
  const { rows: [user] } = await db.query(
    "SELECT * FROM users WHERE email=$1 AND password_hash=$2",
    [email, hash(password)]
  );
  if (!user) return res.status(401).json({ error: "Invalid credentials" });
  const token = randomUUID();
  await db.query("UPDATE users SET token=$1 WHERE id=$2", [token, user.id]);
  res.json({ token, user: { id: user.id, email: user.email, name: user.name } });
});

router.post("/register", async (req, res) => {
  const { email, password, name } = req.body;
  if (!email || !password) return res.status(400).json({ error: "Missing fields" });
  try {
    const { rows: [user] } = await db.query(
      "INSERT INTO users (id,email,password_hash,name) VALUES ($1,$2,$3,$4) RETURNING id,email,name",
      [randomUUID(), email, hash(password), name || email]
    );
    res.json({ user });
  } catch {
    res.status(400).json({ error: "Email already exists" });
  }
});

export default router;
