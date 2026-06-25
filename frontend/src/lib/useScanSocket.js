// frontend/src/lib/useScanSocket.js
"use client";
import { useEffect, useRef, useState } from "react";
import { io } from "socket.io-client";

export function useScanSocket(scanId) {
  const [events, setEvents] = useState([]);
  const [status, setStatus] = useState("connecting");
  const socketRef = useRef(null);

  useEffect(() => {
    if (!scanId) return;

    const socket = io(process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000");
    socketRef.current = socket;

    socket.on("connect", () => {
      socket.emit("subscribe", scanId);
      setStatus("connected");
    });

    socket.on("update", (data) => {
      setEvents((prev) => [...prev, { ...data, ts: Date.now() }]);
      if (data.event === "status") setStatus(data.status);
    });

    socket.on("disconnect", () => setStatus("disconnected"));

    return () => socket.disconnect();
  }, [scanId]);

  return { events, status };
}
