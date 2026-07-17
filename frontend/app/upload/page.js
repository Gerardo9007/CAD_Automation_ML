"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function UploadPage() {
  const router = useRouter();
  const [samples, setSamples] = useState([]);
  const [selected, setSelected] = useState("");
  const [orderQty, setOrderQty] = useState(500);
  const [urgency, setUrgency] = useState("NORMAL");
  const [file, setFile] = useState(null);
  const [customDrawingId, setCustomDrawingId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.listSamples().then((s) => {
      setSamples(s);
      if (s.length) setSelected(s[0].drawing_id);
    });
  }, []);

  async function handleUploadSample(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.uploadSample(selected, Number(orderQty), urgency);
      router.push(`/drawings/${result.drawing_id}/verify`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleUploadFile(e) {
    e.preventDefault();
    if (!file || !customDrawingId) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.uploadFile(file, customDrawingId, Number(orderQty), urgency);
      router.push(`/drawings/${result.drawing_id}/verify`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container">
      <h1>① CAD 업로드</h1>
      <p className="hint">
        실제 잔넬 도면 샘플이 아직 없어(PoC 착수 전 데이터 확보 단계) ezdxf로 생성한 합성 DXF 샘플로 파이프라인을
        검증합니다. DXF를 직접 업로드해도 동일한 ezdxf 파서로 실제 파싱됩니다.
      </p>
      {error && <div className="error">{error}</div>}

      <div className="card">
        <h2>샘플 도면으로 시작</h2>
        <form onSubmit={handleUploadSample}>
          <div className="field">
            <label>도면 선택</label>
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              {samples.map((s) => (
                <option key={s.drawing_id} value={s.drawing_id}>{s.drawing_id}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>주문 수량</label>
            <input type="number" value={orderQty} onChange={(e) => setOrderQty(e.target.value)} />
          </div>
          <div className="field">
            <label>긴급도</label>
            <select value={urgency} onChange={(e) => setUrgency(e.target.value)}>
              <option value="NORMAL">일반</option>
              <option value="URGENT">긴급</option>
              <option value="TOP_PRIORITY">최우선</option>
            </select>
          </div>
          <button className="primary" type="submit" disabled={busy || !selected}>
            {busy ? "Parsing 중..." : "업로드 및 Parsing 실행"}
          </button>
        </form>
      </div>

      <div className="card">
        <h2>직접 DXF 업로드</h2>
        <form onSubmit={handleUploadFile}>
          <div className="field">
            <label>도면번호</label>
            <input value={customDrawingId} onChange={(e) => setCustomDrawingId(e.target.value)} placeholder="예: CH-2026-999" />
          </div>
          <div className="field">
            <label>DXF 파일</label>
            <input type="file" accept=".dxf" onChange={(e) => setFile(e.target.files[0])} />
          </div>
          <button type="submit" disabled={busy || !file || !customDrawingId}>
            {busy ? "Parsing 중..." : "업로드"}
          </button>
        </form>
      </div>
    </div>
  );
}
