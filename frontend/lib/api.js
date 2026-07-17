const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = data && data.detail ? data.detail : res.statusText;
    throw new Error(detail);
  }
  return data;
}

export const api = {
  listSamples: () => request("/drawings/samples"),
  listDrawings: () => request("/drawings"),
  getDrawing: (id) => request(`/drawings/${id}`),
  uploadSample: (sampleDrawingId, orderQty, urgencyLevel) => {
    const form = new FormData();
    form.append("sample_drawing_id", sampleDrawingId);
    form.append("order_qty", orderQty);
    form.append("urgency_level", urgencyLevel);
    return request("/drawings/upload-sample", { method: "POST", body: form });
  },
  uploadFile: (file, drawingId, orderQty, urgencyLevel) => {
    const form = new FormData();
    form.append("file", file);
    form.append("drawing_id", drawingId);
    form.append("order_qty", orderQty);
    form.append("urgency_level", urgencyLevel);
    return request("/drawings/upload", { method: "POST", body: form });
  },
  getVerification: (id) => request(`/drawings/${id}/verification`),
  submitVerification: (id, body) =>
    request(`/drawings/${id}/verification`, { method: "POST", body: JSON.stringify(body) }),
  getBom: (id) => request(`/drawings/${id}/bom`),
  approveBom: (id, body) => request(`/drawings/${id}/bom/approve`, { method: "POST", body: JSON.stringify(body) }),
  getQuote: (id) => request(`/drawings/${id}/quote`),
  approveQuote: (id, body) => request(`/drawings/${id}/quote/approve`, { method: "POST", body: JSON.stringify(body) }),
  getFeedback: (id) => request(`/drawings/${id}/feedback`),
  submitFeedback: (id, body) => request(`/drawings/${id}/feedback`, { method: "POST", body: JSON.stringify(body) }),
  queryAgent: (body) => request(`/agent/query`, { method: "POST", body: JSON.stringify(body) }),
};
