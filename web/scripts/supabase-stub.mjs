// Minimal Supabase stub for smoke-testing the web app without a real project.
// Answers auth requests so middleware/pages can render; returns 401 (no user).
import http from "node:http";

const server = http.createServer((req, res) => {
  const chunks = [];
  req.on("data", (c) => chunks.push(c));
  req.on("end", () => {
    const body = req.url?.includes("/auth/v1/user")
      ? JSON.stringify({ message: "no session" })
      : JSON.stringify([]);
    res.writeHead(req.url?.includes("/auth/v1/user") ? 401 : 200, {
      "content-type": "application/json",
    });
    res.end(body);
  });
});
server.listen(54321, "127.0.0.1", () => console.log("stub on 54321"));
