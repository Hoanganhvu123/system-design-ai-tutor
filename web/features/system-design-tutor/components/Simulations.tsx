"use client";

import React from "react";
import { fmtBytes, fmtCompact } from "../model/lessons";
import type { DemoType } from "../model/types";
import { BarRow, KpiTile, SegmentedControl, SliderField } from "./primitives";

/* 1. NapkinCalculator */
export function NapkinCalculator() {
  const [dau, setDau] = React.useState(10_000_000);
  const [reqPerUser, setReqPerUser] = React.useState(20);
  const [writePct, setWritePct] = React.useState(10);
  const [recordKb, setRecordKb] = React.useState(2);
  const [replicas, setReplicas] = React.useState(3);

  const day = dau * reqPerUser;
  const qps = day / 86_400;
  const peak = qps * 3;
  const wq = qps * (writePct / 100);
  const storage = day * (writePct / 100) * recordKb * 1e3 * 365 * replicas;
  const bwMbps = (peak * recordKb * 1e3 * 8) / 1e6;

  const note =
    peak < 1000
      ? "Kết luận: một database tốt cộng cache là đủ."
      : peak < 20000
        ? "Kết luận: cần cache, read replica và nhiều app server sau load balancer."
        : "Kết luận: vượt một node, tính đến sharding, hàng đợi và CDN.";

  return (
    <div>
      <div className="sd-ctl">
        <label className="sd-slider">
          <span>DAU</span>
          <input
            type="number"
            className="sd-field"
            value={dau}
            min={1}
            onChange={(e) => setDau(Math.max(0, Number(e.target.value) || 0))}
          />
        </label>
        <label className="sd-slider">
          <span>Request / người / ngày</span>
          <input
            type="number"
            className="sd-field"
            value={reqPerUser}
            min={0}
            onChange={(e) => setReqPerUser(Math.max(0, Number(e.target.value) || 0))}
          />
        </label>
        <SliderField
          label="Tỷ lệ ghi (%)"
          displayValue={`${writePct}%`}
          value={writePct}
          min={1}
          max={100}
          onChange={setWritePct}
        />
        <SliderField
          label="Kích thước bản ghi (KB)"
          displayValue={`${recordKb}`}
          value={recordKb}
          min={1}
          max={500}
          onChange={setRecordKb}
        />
        <SliderField
          label="Số bản sao"
          displayValue={`${replicas}`}
          value={replicas}
          min={1}
          max={5}
          onChange={setReplicas}
        />
      </div>
      <div className="sd-kpis">
        <KpiTile label="QPS trung bình" value={fmtCompact(qps)} />
        <KpiTile label="QPS đỉnh (×3)" value={fmtCompact(peak)} tone="hot" />
        <KpiTile label="QPS ghi" value={fmtCompact(wq)} />
        <KpiTile label="Dung lượng / năm" value={fmtBytes(storage)} tone="hot" />
        <KpiTile label="Băng thông đỉnh" value={`${fmtCompact(bwMbps)} Mbps`} />
      </div>
      <p className="sd-note">{note}</p>
    </div>
  );
}

/* 2. LatencyLadder */
export function LatencyLadder() {
  const items: Array<[string, number]> = [
    ["Tham chiếu L1 cache", 1],
    ["Đọc RAM", 100],
    ["Nén 1 KB", 2e3],
    ["Đọc ngẫu nhiên SSD", 1e5],
    ["Round-trip trong data center", 5e5],
    ["Đọc 1 MB tuần tự SSD", 1e6],
    ["Seek ổ HDD", 1e7],
    ["Round-trip Việt Nam ⇄ Mỹ", 2e8],
  ];
  const fmtNs = (n: number) =>
    n >= 1e6 ? `${n / 1e6} ms` : n >= 1e3 ? `${n / 1e3} µs` : `${n} ns`;

  return (
    <div>
      <div className="sd-rows">
        {items.map(([label, ns]) => (
          <BarRow
            key={label}
            label={label}
            pct={Math.max(3, (Math.log10(ns) / Math.log10(2e8)) * 100)}
            valueText={fmtNs(ns)}
          />
        ))}
      </div>
      <p className="sd-note">Thanh dài theo log₁₀ của nano giây. Số liệu là bậc độ lớn, khoảng.</p>
    </div>
  );
}

/* 3. ScaleJourney */
export function ScaleJourney() {
  const stages = [
    ["1", 1, "Một máy chạy cả web và DB. Đủ cho bản demo.", "Web và DB tranh CPU, RAM; máy chết là sập hết."],
    ["1 k", 1e3, "Tách DB ra máy riêng, trỏ domain bằng DNS.", "Một web server là điểm chết duy nhất."],
    ["10 k", 1e4, "Load balancer trước nhiều web server stateless; session ra Redis.", "DB đọc quá tải."],
    ["100 k", 1e5, "Cache cho dữ liệu nóng, CDN cho file tĩnh, read replica cho đọc.", "Việc chậm (email, ảnh) chặn request."],
    ["1 M", 1e6, "Hàng đợi + worker cho việc nền, autoscale web, monitoring và alert.", "Ghi vượt một DB primary, dữ liệu lên TB."],
    ["10 M", 1e7, "Shard DB theo user_id, thêm region thứ hai, tách service theo domain.", "Vận hành và chi phí: cần SRE, on-call, chaos test."],
  ] as const;

  const [step, setStep] = React.useState("3");
  const s = Number(step);
  const [, users, note, nextBottleneck] = stages[s];
  const peak = ((users * 0.3 * 30) / 86_400) * 3;
  const web = s < 2 ? 1 : Math.max(2, Math.ceil(peak / 300));
  const rep = s < 3 ? 0 : s === 3 ? 2 : s === 4 ? 3 : 6;

  const pos: Record<string, [number, number]> = {
    client: [60, 165],
    dns: [190, 95],
    cdn: [190, 235],
    lb: [320, 165],
    app: [450, 165],
    queue: [450, 285],
    cache: [620, 45],
    db: [620, 135],
    rep: [620, 225],
    work: [620, 300],
    dc2: [780, 165],
  };

  const has: Record<string, boolean> = {
    client: true,
    app: true,
    dns: s >= 1,
    db: s >= 1,
    lb: s >= 2,
    cdn: s >= 3,
    cache: s >= 3,
    rep: s >= 3,
    queue: s >= 4,
    work: s >= 4,
    dc2: s >= 5,
  };
  const born: Record<string, number> = {
    dns: 1,
    db: 1,
    lb: 2,
    cdn: 3,
    cache: 3,
    rep: 3,
    queue: 4,
    work: 4,
    dc2: 5,
  };
  const labels: Record<string, string> = {
    client: "Người dùng",
    dns: "DNS",
    cdn: "CDN",
    lb: "Load balancer",
    app: s === 0 ? "Web + DB" : `Web ×${web}`,
    queue: "Hàng đợi",
    cache: "Cache (Redis)",
    db: s === 5 ? "DB · 4 shard" : "DB primary",
    rep: `Replica ×${rep}`,
    work: `Worker ×${Math.max(2, Math.ceil(web / 3))}`,
    dc2: "Region 2",
  };
  const edges: Array<[string, string]> = [
    ["client", "dns"],
    ["client", "cdn"],
    ["client", has.lb ? "lb" : "app"],
    ["lb", "app"],
    ["app", "cache"],
    ["app", "db"],
    ["db", "rep"],
    ["app", "queue"],
    ["queue", "work"],
    ["db", "dc2"],
  ];

  return (
    <div>
      <div className="sd-ctl">
        <SegmentedControl
          value={step}
          onChange={setStep}
          options={stages.map((st, idx) => ({ value: String(idx), label: `${st[0]} user` }))}
        />
      </div>
      <svg className="sd-flow" viewBox="0 0 860 330" role="img" aria-label="Sơ đồ kiến trúc theo số user">
        {edges.map(([a, b]) => {
          if (!has[a] || !has[b]) return null;
          const [ax, ay] = pos[a];
          const [bx, by] = pos[b];
          return (
            <path
              key={`${a}-${b}`}
              d={`M${ax + 55} ${ay}C${(ax + bx) / 2 + 30} ${ay} ${(ax + bx) / 2} ${by} ${bx - 55} ${by}`}
              stroke="var(--sd-border-default)"
              strokeWidth={1.6}
              fill="none"
            />
          );
        })}
        {Object.entries(pos).map(([key, [x, y]]) => {
          if (!has[key]) return null;
          const isNew = born[key] === s;
          const isInfra = key === "lb" || key === "app";
          return (
            <g key={key}>
              <rect
                x={x - 55}
                y={y - 20}
                width={110}
                height={40}
                rx={12}
                fill={
                  isNew ? "var(--sd-accent)" : isInfra ? "var(--sd-accent-soft)" : "var(--sd-paper)"
                }
                stroke={isNew || isInfra ? "var(--sd-accent)" : "var(--sd-border-default)"}
              />
              <text
                x={x}
                y={y + 5}
                textAnchor="middle"
                fontSize={12.5}
                fontWeight={500}
                fill={isNew ? "var(--sd-on-accent)" : "var(--sd-ink-strong)"}
              >
                {labels[key]}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="sd-kpis" style={{ marginTop: 12 }}>
        <KpiTile label="QPS đỉnh" value={fmtCompact(peak)} tone="hot" />
        <KpiTile label="Web server" value={`${web}`} />
        <KpiTile
          label="Dữ liệu / năm (×3 bản)"
          value={fmtBytes(users * 0.3 * 5 * 2e3 * 365 * 3)}
        />
      </div>
      <p className="sd-note">
        {note} Ô cam là thành phần mới ở bậc này. Nút thắt kế tiếp: {nextBottleneck}
      </p>
    </div>
  );
}

/* 4. QueueBacklogSim */
export function QueueBacklogSim() {
  const [producer, setProducer] = React.useState(200);
  const [workers, setWorkers] = React.useState(8);
  const [burstMode, setBurstMode] = React.useState<"1" | "0">("1");

  const capacity = workers * 25;
  let backlog = 0;
  let maxBacklog = 0;
  const pts: Array<[number, number]> = [];
  for (let t = 0; t < 60; t++) {
    const incoming = burstMode === "1" && t >= 20 && t < 30 ? producer * 3 : producer;
    backlog = Math.max(0, backlog + incoming - capacity);
    maxBacklog = Math.max(maxBacklog, backlog);
    if (t % 5 === 4) pts.push([t + 1, backlog]);
  }
  const top = Math.max(1, maxBacklog);
  const growing = pts[pts.length - 1][1] > pts[pts.length - 3][1];

  return (
    <div>
      <div className="sd-ctl">
        <SliderField
          label="Producer (msg/s)"
          displayValue={`${producer}`}
          value={producer}
          min={20}
          max={600}
          step={10}
          onChange={setProducer}
        />
        <SliderField
          label="Số worker (25 msg/s mỗi worker)"
          displayValue={`${workers}`}
          value={workers}
          min={1}
          max={30}
          onChange={setWorkers}
        />
        <SegmentedControl
          value={burstMode}
          onChange={setBurstMode}
          options={[
            { value: "1", label: "Có đỉnh ×3 ở giây 20–30" },
            { value: "0", label: "Đều" },
          ]}
        />
      </div>
      <div className="sd-rows">
        {pts.map(([sec, val]) => (
          <BarRow
            key={sec}
            label={`Giây ${sec}`}
            pct={(val / top) * 100}
            valueText={fmtCompact(val)}
          />
        ))}
      </div>
      <div className="sd-kpis" style={{ marginTop: 14 }}>
        <KpiTile label="Backlog lớn nhất" value={fmtCompact(maxBacklog)} tone="hot" />
        <KpiTile label="Chờ lâu nhất" value={`${(maxBacklog / capacity).toFixed(1)} s`} />
        <KpiTile
          label={growing ? "Không ổn định: backlog tăng mãi" : "Ổn định"}
          value={`${fmtCompact(capacity)} / ${fmtCompact(producer)}`}
          tone={growing ? "bad" : "default"}
        />
      </div>
    </div>
  );
}

/* 5. RateLimiterSim */
export function RateLimiterSim() {
  const [bucket, setBucket] = React.useState(20);
  const [refill, setRefill] = React.useState(8);
  const [pattern, setPattern] = React.useState<"b" | "e" | "r">("b");

  const { rows, ok, denied, top } = React.useMemo(() => {
    const profiles: Record<"b" | "e" | "r", number[]> = {
      b: [45, 30, 0, 0, 5, 5, 40, 0, 0, 0, 10, 10],
      e: Array.from({ length: 12 }, () => 12),
      r: [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24],
    };
    const traffic = profiles[pattern];
    const peakTraffic = Math.max(...traffic, 1);

    let tokens = bucket;
    let totalOk = 0;
    let totalDenied = 0;
    const computedRows: Array<{ sec: number; reqs: number; allowed: number; rejected: number }> = [];
    for (let idx = 0; idx < traffic.length; idx++) {
      const reqs = traffic[idx];
      if (idx > 0) tokens = Math.min(bucket, tokens + refill);
      const allowed = Math.min(Math.floor(tokens), reqs);
      tokens -= allowed;
      totalOk += allowed;
      totalDenied += reqs - allowed;
      computedRows.push({ sec: idx + 1, reqs, allowed, rejected: reqs - allowed });
    }
    return { rows: computedRows, ok: totalOk, denied: totalDenied, top: peakTraffic };
  }, [bucket, refill, pattern]);

  return (
    <div>
      <div className="sd-ctl">
        <SliderField
          label="Dung tích xô B"
          displayValue={`${bucket}`}
          value={bucket}
          min={1}
          max={60}
          onChange={setBucket}
        />
        <SliderField
          label="Nạp r (token/s)"
          displayValue={`${refill}`}
          value={refill}
          min={1}
          max={30}
          onChange={setRefill}
        />
        <SegmentedControl
          value={pattern}
          onChange={setPattern}
          options={[
            { value: "b", label: "Burst rồi im" },
            { value: "e", label: "Đều 12/s" },
            { value: "r", label: "Tăng dần" },
          ]}
        />
      </div>
      <div className="sd-rows">
        {rows.map((r) => (
          <BarRow
            key={r.sec}
            label={`Giây ${r.sec} · ${r.reqs} req`}
            pct={(r.allowed / top) * 100}
            secondPct={(r.rejected / top) * 100}
            valueText={`${r.allowed} qua`}
          />
        ))}
      </div>
      <div className="sd-kpis" style={{ marginTop: 14 }}>
        <KpiTile label="Được qua" value={`${ok}`} tone="hot" />
        <KpiTile label="Bị từ chối (429)" value={`${denied}`} />
        <KpiTile label="Tỷ lệ qua" value={`${Math.round((ok / Math.max(1, ok + denied)) * 100)}%`} />
      </div>
      <p className="sd-note">Phần cam là request được qua, phần đỏ bị trả 429.</p>
    </div>
  );
}

/* 6. ReplicationSim */
export function ReplicationSim() {
  const [mode, setMode] = React.useState<"async" | "sync" | "q">("q");
  const [n, setN] = React.useState(5);
  const [wRaw, setW] = React.useState(3);
  const [rRaw, setR] = React.useState(3);

  const w = Math.min(wRaw, n);
  const r = Math.min(rRaw, n);
  const ack = [2, 5, 9, 15, 40, 80, 120];
  const names = [
    "Leader (cùng máy)",
    "Replica cùng AZ",
    "Replica cùng AZ",
    "Replica khác AZ",
    "Replica khác AZ",
    "Replica region khác",
    "Replica region khác",
  ];
  const need = mode === "async" ? 1 : mode === "sync" ? n : w;
  const lat = ack[need - 1];
  const strong = mode === "sync" || (mode === "q" && r + w > n);
  const loss = mode === "async";
  const down = mode === "sync" ? 0 : mode === "q" ? n - w : n - 1;

  return (
    <div>
      <div className="sd-ctl">
        <SegmentedControl
          value={mode}
          onChange={setMode}
          options={[
            { value: "async", label: "Async" },
            { value: "sync", label: "Sync" },
            { value: "q", label: "Quorum" },
          ]}
        />
        <SliderField label="N bản sao" displayValue={`${n}`} value={n} min={3} max={7} onChange={setN} />
        <SliderField
          label="W (ghi chờ)"
          displayValue={`${w}`}
          value={w}
          min={1}
          max={n}
          disabled={mode !== "q"}
          onChange={setW}
        />
        <SliderField
          label="R (đọc hỏi)"
          displayValue={`${r}`}
          value={r}
          min={1}
          max={n}
          disabled={mode !== "q"}
          onChange={setR}
        />
      </div>
      <div className="sd-rows">
        {ack.slice(0, n).map((ms, idx) => (
          <BarRow
            key={`${names[idx]}-${idx}`}
            label={names[idx]}
            pct={(ms / 120) * 100}
            valueText={`${ms} ms`}
            variant={idx < need ? "primary" : "secondary"}
          />
        ))}
      </div>
      <div className="sd-kpis" style={{ marginTop: 14 }}>
        <KpiTile label="Độ trễ ghi" value={`${lat} ms`} tone="hot" />
        <KpiTile label="Đọc luôn mới nhất?" value={strong ? "Có" : "Không"} tone={strong ? "default" : "hot"} />
        <KpiTile label="Leader chết có mất ghi?" value={loss ? "Có thể" : "Không"} tone={loss ? "bad" : "default"} />
        <KpiTile label="Ghi vẫn chạy khi chết" value={`${down} bản`} />
      </div>
      <p className="sd-note">
        {mode === "q"
          ? `R + W = ${r + w} ${r + w > n ? ">" : "≤"} N = ${n}: ${
              r + w > n ? "tập đọc và tập ghi luôn giao nhau." : "có thể đọc trúng toàn bản cũ."
            }`
          : "Thanh cam là các bản phải chờ xác nhận trước khi trả lời client."}
      </p>
    </div>
  );
}

/* 7. LoadBalancerSim */
export function LoadBalancerSim() {
  const [algo, setAlgo] = React.useState<"rr" | "lc" | "p2">("rr");
  const [servers, setServers] = React.useState(4);
  const [peaks, setPeaks] = React.useState<number[]>([]);

  const runSim = (nextAlgo: "rr" | "lc" | "p2", count: number) => {
    let seed = 7;
    const rand = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const active: number[][] = Array.from({ length: count }, () => []);
    const nextPeaks = Array.from({ length: count }, () => 0);
    let rr = 0;
    for (let t = 0; t < 40; t++) {
      for (let i = 0; i < count; i++) {
        active[i] = active[i].map((x) => x - 1).filter((x) => x > 0);
      }
      const cost = rand() < 0.2 ? 12 + Math.floor(rand() * 9) : 1 + Math.floor(rand() * 4);
      let target = 0;
      if (nextAlgo === "rr") target = rr++ % count;
      else if (nextAlgo === "lc") {
        target = active.reduce((best, list, idx) => (list.length < active[best].length ? idx : best), 0);
      } else {
        const x = Math.floor(rand() * count);
        const y = Math.floor(rand() * count);
        target = active[x].length <= active[y].length ? x : y;
      }
      active[target].push(cost);
      nextPeaks[target] = Math.max(nextPeaks[target], active[target].length);
    }
    setPeaks(nextPeaks);
  };

  const maxPeak = Math.max(1, ...peaks);
  const labelAlgo = { rr: "round robin", lc: "least conn", p2: "2 ngẫu nhiên" }[algo];

  return (
    <div>
      <div className="sd-ctl">
        <SegmentedControl
          value={algo}
          onChange={(v) => {
            setAlgo(v);
            if (peaks.length) runSim(v, servers);
          }}
          options={[
            { value: "rr", label: "Round robin" },
            { value: "lc", label: "Least conn" },
            { value: "p2", label: "Chọn 2 ngẫu nhiên" },
          ]}
        />
        <SliderField
          label="Số server"
          displayValue={`${servers}`}
          value={servers}
          min={2}
          max={6}
          onChange={(v) => {
            setServers(v);
            setPeaks([]);
          }}
        />
        <button type="button" className="sd-btn sd-btn--primary" onClick={() => runSim(algo, servers)}>
          Gửi 40 request
        </button>
      </div>
      <svg className="sd-flow" viewBox="0 0 640 230" role="img" aria-label="Sơ đồ load balancer">
        <rect x={20} y={95} width={90} height={44} rx={10} fill="var(--sd-surface-2)" stroke="var(--sd-border-default)" />
        <text x={65} y={122} textAnchor="middle" fontSize={13} fill="var(--sd-ink-strong)">
          Client
        </text>
        <rect x={180} y={90} width={120} height={54} rx={12} fill="var(--sd-accent-soft)" stroke="var(--sd-accent)" />
        <text x={240} y={114} textAnchor="middle" fontSize={13} fontWeight={500} fill="var(--sd-ink-strong)">
          Load balancer
        </text>
        <text x={240} y={132} textAnchor="middle" fontSize={11.5} fill="var(--sd-ink-muted)">
          {labelAlgo}
        </text>
        <path d="M110 117H180" stroke="var(--sd-border-default)" strokeWidth={2} />
        {Array.from({ length: servers }, (_, idx) => {
          const y = 12 + idx * (206 / servers);
          const h = 206 / servers - 8;
          const p = peaks[idx] || 0;
          return (
            <g key={idx}>
              <path
                d={`M300 117C340 117 340 ${y + h / 2} 380 ${y + h / 2}`}
                stroke="var(--sd-border-default)"
                fill="none"
                strokeWidth={1.5}
              />
              <rect x={380} y={y} width={240} height={h} rx={8} fill="var(--sd-paper)" stroke="var(--sd-border-default)" />
              <rect x={380} y={y} width={(240 * p) / maxPeak} height={h} rx={8} fill="var(--sd-accent)" opacity={0.85} />
              <text x={392} y={y + h / 2 + 4} fontSize={12} fill="var(--sd-ink-strong)">
                Server {idx + 1}
                {peaks.length ? ` · đỉnh ${p}` : ""}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="sd-note">
        {peaks.length
          ? `Server bận nhất gánh ${Math.max(...peaks)} kết nối cùng lúc, nhàn nhất ${Math.min(...peaks)}. Chênh càng nhỏ, chia tải càng đều.`
          : "Request nặng nhẹ khác nhau (1–20 đơn vị thời gian). Bấm Gửi 40 request để xem đỉnh kết nối."}
      </p>
    </div>
  );
}

/* 8. CacheHitSim */
export function CacheHitSim() {
  const [hitPct, setHitPct] = React.useState(90);
  const [readQps, setReadQps] = React.useState(10_000);

  const hit = hitPct / 100;
  const dbQps = readQps * (1 - hit);
  const latency = hit * 1 + (1 - hit) * 21;
  const loadPct = (dbQps / 3000) * 100;

  return (
    <div>
      <div className="sd-ctl">
        <SliderField
          label="Hit ratio"
          displayValue={`${hitPct.toFixed(1)}%`}
          value={hitPct}
          min={0}
          max={99.9}
          step={0.1}
          onChange={setHitPct}
        />
        <SliderField
          label="QPS đọc"
          displayValue={fmtCompact(readQps)}
          value={readQps}
          min={1000}
          max={100_000}
          step={1000}
          onChange={setReadQps}
        />
      </div>
      <div className="sd-kpis">
        <KpiTile label="QPS xuống DB" value={fmtCompact(dbQps)} tone="hot" />
        <KpiTile label="Độ trễ trung bình" value={`${latency.toFixed(1)} ms`} />
        <KpiTile label="Tải DB" value={`${loadPct.toFixed(0)}%`} tone={loadPct > 100 ? "bad" : "default"} />
      </div>
      <div className="sd-rows" style={{ marginTop: 14 }}>
        <BarRow label="Phục vụ từ cache" pct={hit * 100} valueText={fmtCompact(readQps * hit)} />
        <BarRow label="Xuống database" pct={(dbQps / readQps) * 100} valueText={fmtCompact(dbQps)} />
        <BarRow
          label="Sức chịu DB"
          pct={Math.min(100, (3000 / readQps) * 100)}
          valueText="3.0 k"
          variant="secondary"
        />
      </div>
      {loadPct > 100 && (
        <p className="sd-error" style={{ marginTop: 10 }}>
          DB quá tải: tăng hit ratio, thêm replica hoặc giảm QPS.
        </p>
      )}
      <p className="sd-note">Cache ~1 ms, DB ~20 ms, một DB chịu khoảng 3 000 QPS đọc. Số giả định.</p>
    </div>
  );
}

/* 9. HashRing */
function hash01(str: string): number {
  let x = 2166136261;
  for (let i = 0; i < str.length; i++) {
    x ^= str.charCodeAt(i);
    x = Math.imul(x, 16777619);
  }
  x ^= x >>> 16;
  x = Math.imul(x, 0x85ebca6b);
  x ^= x >>> 13;
  x = Math.imul(x, 0xc2b2ae35);
  x ^= x >>> 16;
  return (x >>> 0) / 4294967296;
}

function ownerForKey(k: number, nodeCount: number): number {
  const nodes = Array.from({ length: nodeCount }, (_, i) => [hash01(`node-${i}x`), i] as const).sort(
    (a, b) => a[0] - b[0],
  );
  const pos = hash01(`key${k}`);
  return (nodes.find((x) => x[0] >= pos) ?? nodes[0])[1];
}

export function HashRing() {
  const [n, setN] = React.useState(3);
  const [prev, setPrev] = React.useState<{ owners: number[]; count: number } | null>(null);
  const colors = ["var(--data-1)", "var(--data-2)", "var(--data-3)", "var(--data-4)", "#8a6fd1", "var(--sd-ink-muted)"];

  const owners = Array.from({ length: 36 }, (_, k) => ownerForKey(k, n));
  let moved = 0;
  let modMoved = 0;
  if (prev) {
    owners.forEach((o, k) => {
      if (o !== prev.owners[k]) moved++;
      if (k % n !== k % prev.count) modMoved++;
    });
  }

  const cx = 320;
  const cy = 165;
  const R = 130;
  const pt = (f: number, r: number): [number, number] => [
    cx + r * Math.sin(f * 2 * Math.PI),
    cy - r * Math.cos(f * 2 * Math.PI),
  ];

  const changeNodes = (delta: number) => {
    const next = n + delta;
    if (next < 2 || next > 6) return;
    setPrev({ owners, count: n });
    setN(next);
  };

  return (
    <div>
      <div className="sd-ctl">
        <button type="button" className="sd-btn sd-btn--primary" onClick={() => changeNodes(1)}>
          Thêm node
        </button>
        <button type="button" className="sd-btn" onClick={() => changeNodes(-1)}>
          Bớt node
        </button>
        <span className="sd-note" style={{ margin: 0 }}>
          {prev
            ? "Chấm viền đậm là key vừa đổi node."
            : "Thêm hoặc bớt một node để xem bao nhiêu key phải di chuyển."}
        </span>
      </div>
      <svg className="sd-flow" viewBox="0 0 640 330" role="img" aria-label="Vòng consistent hashing">
        <circle cx={cx} cy={cy} r={R} fill="none" stroke="var(--sd-border-default)" strokeWidth={2} />
        {owners.map((owner, k) => {
          const [x, y] = pt(hash01(`key${k}`), R);
          const isMoved = Boolean(prev && owner !== prev.owners[k]);
          return (
            <circle
              key={k}
              cx={x}
              cy={y}
              r={isMoved ? 7 : 5}
              fill={colors[owner]}
              stroke={isMoved ? "var(--sd-ink-strong)" : undefined}
              strokeWidth={isMoved ? 2 : 0}
            />
          );
        })}
        {Array.from({ length: n }, (_, idx) => {
          const f = hash01(`node-${idx}x`);
          const [x, y] = pt(f, R);
          const [tx, ty] = pt(f, R + 28);
          return (
            <g key={idx}>
              <rect
                x={x - 11}
                y={y - 11}
                width={22}
                height={22}
                rx={5}
                fill={colors[idx]}
                stroke="var(--sd-canvas)"
                strokeWidth={3}
              />
              <text x={tx} y={ty + 4} textAnchor="middle" fontSize={12.5} fontWeight={500} fill="var(--sd-ink-strong)">
                Node {idx + 1}
              </text>
            </g>
          );
        })}
        <text x={cx} y={cy - 4} textAnchor="middle" fontSize={22} fontFamily="Lora, serif" fill="var(--sd-ink-strong)">
          {n} node
        </text>
        <text x={cx} y={cy + 18} textAnchor="middle" fontSize={12} fill="var(--sd-ink-muted)">
          36 key
        </text>
      </svg>
      {prev && (
        <div className="sd-kpis">
          <KpiTile label="Consistent hashing" value={`${moved}/36 key`} tone="hot" />
          <KpiTile label="Nếu dùng key % N" value={`${modMoved}/36 key`} />
        </div>
      )}
    </div>
  );
}

/* 10. AgentLoop */
export function AgentLoop() {
  const nodes: Record<string, [number, number, string]> = {
    u: [70, 110, "Người dùng"],
    m: [250, 50, "LLM"],
    t: [450, 50, "Tool"],
    o: [450, 170, "Kết quả"],
    a: [250, 170, "Trả lời"],
  };
  const steps: Array<[string, string]> = [
    ["u", 'user: “Giá Redis Cloud 1 GB mỗi tháng?”'],
    ["m", "llm: cần dữ liệu mới → gọi web_search"],
    ["t", 'tool web_search(q="Redis Cloud 1GB pricing")'],
    ["o", "observation: 3 kết quả, trích đoạn giá"],
    ["m", "llm: đủ thông tin? chưa rõ vùng → gọi lại"],
    ["t", 'tool web_search(q="... region ap-southeast")'],
    ["o", "observation: bảng giá theo vùng"],
    ["m", "llm: đủ, không gọi tool nữa → dừng vòng"],
    ["a", "answer: tóm tắt giá kèm nguồn trích dẫn"],
  ];

  const [stepIdx, setStepIdx] = React.useState(-1);
  const [playing, setPlaying] = React.useState(false);

  React.useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev < steps.length - 1) return prev + 1;
        setPlaying(false);
        return prev;
      });
    }, 900);
    return () => window.clearInterval(id);
  }, [playing, steps.length]);

  const activeKey = stepIdx >= 0 ? steps[stepIdx][0] : "";
  const edges: Array<[string, string]> = [
    ["u", "m"],
    ["m", "t"],
    ["t", "o"],
    ["o", "m"],
    ["m", "a"],
  ];

  return (
    <div>
      <div className="sd-ctl">
        <button
          type="button"
          className="sd-btn sd-btn--primary"
          onClick={() => setStepIdx((prev) => Math.min(steps.length - 1, prev + 1))}
        >
          Bước tiếp
        </button>
        <button
          type="button"
          className="sd-btn"
          onClick={() => {
            if (playing) setPlaying(false);
            else {
              if (stepIdx >= steps.length - 1) setStepIdx(-1);
              setPlaying(true);
            }
          }}
        >
          {playing ? "Dừng" : "Tự chạy"}
        </button>
        <button
          type="button"
          className="sd-btn"
          onClick={() => {
            setPlaying(false);
            setStepIdx(-1);
          }}
        >
          Làm lại
        </button>
      </div>
      <svg className="sd-flow" viewBox="0 0 640 220" role="img" aria-label="Vòng lặp agent">
        <defs>
          <marker id="sd-arrow-head" viewBox="0 0 10 10" refX={40} refY={5} markerWidth={7} markerHeight={7} orient="auto">
            <path d="M0 0L10 5L0 10z" fill="var(--sd-ink-muted)" />
          </marker>
        </defs>
        {edges.map(([a, b]) => (
          <path
            key={`${a}-${b}`}
            d={`M${nodes[a][0]} ${nodes[a][1]}L${nodes[b][0]} ${nodes[b][1]}`}
            stroke="var(--sd-border-default)"
            strokeWidth={2}
            markerEnd="url(#sd-arrow-head)"
          />
        ))}
        {Object.entries(nodes).map(([k, [x, y, label]]) => {
          const on = k === activeKey;
          return (
            <g key={k}>
              <rect
                x={x - 58}
                y={y - 22}
                width={116}
                height={44}
                rx={12}
                fill={on ? "var(--sd-accent)" : "var(--sd-paper)"}
                stroke={on ? "var(--sd-accent)" : "var(--sd-border-default)"}
              />
              <text
                x={x}
                y={y + 5}
                textAnchor="middle"
                fontSize={13.5}
                fontWeight={500}
                fill={on ? "var(--sd-on-accent)" : "var(--sd-ink-strong)"}
              >
                {label}
              </text>
            </g>
          );
        })}
        <text x={560} y={114} textAnchor="middle" fontSize={12} fill="var(--sd-ink-muted)">
          bước {Math.max(0, stepIdx + 1)}/{steps.length}
        </text>
      </svg>
      <pre className="sd-trace" aria-live="polite">
        {stepIdx < 0
          ? "Bấm “Bước tiếp” để chạy từng sự kiện."
          : steps
              .slice(0, stepIdx + 1)
              .map((s, idx) => `${String(idx + 1).padStart(2, " ")}. ${s[1]}`)
              .join("\n")}
      </pre>
    </div>
  );
}

/* 11. ArchitectureLayers — DeepTutor + LangGraph 5-Layer DAG */
export function ArchitectureLayers() {
  const blocks: Record<string, [string, string]> = {
    cli: ["CLI / REST SSE", "Lệnh deeptutor run … và REST/SSE /api/system-design-tutor."],
    ws: ["WebSocket /ws", "Giao diện web nhận luồng sự kiện bền qua /ws."],
    sdk: ["Python SDK", "Nhúng DeepTutorApp vào ứng dụng khác bằng code."],
    svc: ["TurnApplicationService", "Lưu bền lượt hội thoại, điều phối và phát lại sự kiện khi client kết nối lại."],
    graph: [
      "Layer 4 · LangGraph StateGraph",
      "DeepTutorGraph biên dịch từ StateGraph + Checkpointer (agent_factory → graph → graph_routes → runtime).",
    ],
    nodes: [
      "Layer 3 · Cognitive Nodes",
      "supervisor → grounding → tools (Read-Pool/Write-Barrier) → tutor / capability → quality_gate (max 1 repair).",
    ],
    tool: [
      "Layer 2 · Tools, Events & Prompts",
      "ToolEnvelope thống nhất, AgentEventEmitter (StreamBus + SSE), prompt caching và skill packs.",
    ],
    cap: [
      "Layer 1 · Curriculum & Grounding",
      "13 bài System Design/Agent, bộ mô phỏng toán học chính xác và Quality Gate không phụ thuộc Layer 2–4.",
    ],
    state: [
      "Layer 0 · States & Schemas",
      "DeepTutorState TypedDict và Pydantic schemas thuần, 0 upward imports, kiểm chứng tự động bằng AST test.",
    ],
  };

  const rows = [["cli", "ws", "sdk"], ["svc"], ["graph"], ["nodes"], ["tool", "cap"], ["state"]];
  const [selected, setSelected] = React.useState("graph");

  return (
    <div>
      <div style={{ display: "grid", gap: 10 }}>
        {rows.map((row, rowIdx) => (
          <React.Fragment key={row.join("-")}>
            <div style={{ display: "grid", gridTemplateColumns: `repeat(${row.length}, minmax(0, 1fr))`, gap: 10 }}>
              {row.map((key) => (
                <button
                  key={key}
                  type="button"
                  className={`sd-node${selected === key ? " sd-node--active" : ""}`}
                  onClick={() => setSelected(key)}
                >
                  {blocks[key][0]}
                </button>
              ))}
            </div>
            {rowIdx < rows.length - 1 && <div className="sd-arrow">↓</div>}
          </React.Fragment>
        ))}
      </div>
      <div className="sd-quiz" style={{ marginTop: 14 }}>
        <h3>{blocks[selected][0]}</h3>
        <div className="sd-why" style={{ margin: 0 }}>
          {blocks[selected][1]}
        </div>
      </div>
    </div>
  );
}

/* 12. RagPipeline */
export function RagPipeline() {
  const steps = [
    ["Tách", "Đọc PDF, HTML, slide thành văn bản sạch, giữ tiêu đề và trang."],
    ["Chunk", "Chia thành đoạn vài trăm token, có chồng lấn 10–20% để không cắt ngang ý."],
    ["Embed", "Mỗi chunk thành một vector; câu hỏi cũng embed bằng cùng model."],
    ["Index", "Lưu vector (HNSW) và chỉ mục từ khóa BM25 song song."],
    ["Retrieve", "Lấy top 50 bằng hybrid search."],
    ["Rerank", "Cross-encoder chấm lại, giữ top-k tốt nhất."],
    ["Generate", "Ghép chunk vào prompt, yêu cầu trích dẫn nguồn cho từng ý."],
  ] as const;

  const [stage, setStage] = React.useState("1");
  const [chunkSize, setChunkSize] = React.useState(500);
  const [topK, setTopK] = React.useState(5);

  const count = Math.ceil(100_000 / chunkSize);
  const ctxTokens = chunkSize * topK;
  const focus = Math.max(5, 100 - Math.log2(chunkSize / 100) * 15);

  return (
    <div>
      <div className="sd-ctl">
        <SegmentedControl
          value={stage}
          onChange={setStage}
          options={steps.map((s, idx) => ({ value: String(idx), label: s[0] }))}
        />
      </div>
      <p className="sd-why" style={{ margin: "0 0 16px" }}>
        {steps[Number(stage)][1]}
      </p>
      <div className="sd-ctl">
        <SliderField
          label="Chunk size (token)"
          displayValue={`${chunkSize}`}
          value={chunkSize}
          min={100}
          max={4000}
          step={100}
          onChange={setChunkSize}
        />
        <SliderField label="Top-k" displayValue={`${topK}`} value={topK} min={1} max={20} onChange={setTopK} />
      </div>
      <div className="sd-kpis">
        <KpiTile label="Số chunk (sách 100 k token)" value={fmtCompact(count)} />
        <KpiTile label="Token đưa vào prompt" value={fmtCompact(ctxTokens)} tone={ctxTokens > 16_000 ? "hot" : "default"} />
        <KpiTile label="Độ tập trung ước lượng" value={`${focus.toFixed(0)}%`} />
      </div>
    </div>
  );
}

/* 13. OrchestrationCompare */
export function OrchestrationCompare() {
  const [pattern, setPattern] = React.useState<"seq" | "par" | "hie">("seq");
  const durations = [8, 12, 6, 10, 9, 7];

  let rows: Array<[string, number, number]> = [];
  let total = 0;
  let tokensK = 0;
  if (pattern === "seq") {
    durations.forEach((d, idx) => {
      rows.push([`Việc ${idx + 1}`, total, d]);
      total += d;
    });
    tokensK = durations.length * 2;
  } else if (pattern === "par") {
    durations.forEach((d, idx) => rows.push([`Worker ${idx + 1}`, 0, d]));
    total = Math.max(...durations);
    rows.push(["Gộp kết quả", total, 5]);
    total += 5;
    tokensK = durations.length * 5 + 3;
  } else {
    const groups = [
      [0, 1, 2],
      [3, 4, 5],
    ];
    groups.forEach((g, gIdx) => {
      g.forEach((i) => rows.push([`Nhóm ${gIdx + 1} · việc ${i + 1}`, 2, durations[i]]));
    });
    const m = 2 + Math.max(...durations);
    rows = [["Chia việc", 0, 2], ...rows, ["Trưởng nhóm gộp", m, 3], ["Gộp cuối", m + 3, 4]];
    total = m + 7;
    tokensK = durations.length * 5 + 2 * 4 + 3;
  }

  return (
    <div>
      <div className="sd-ctl">
        <SegmentedControl
          value={pattern}
          onChange={setPattern}
          options={[
            { value: "seq", label: "Tuần tự" },
            { value: "par", label: "Song song" },
            { value: "hie", label: "Phân cấp" },
          ]}
        />
      </div>
      <div className="sd-rows">
        {rows.map(([label, start, dur]) => (
          <BarRow
            key={label}
            label={label}
            offsetPct={(start / total) * 100}
            pct={(dur / total) * 100}
            valueText={`${dur}s`}
          />
        ))}
      </div>
      <div className="sd-kpis" style={{ marginTop: 14 }}>
        <KpiTile label="Tổng thời gian" value={`${total}s`} tone="hot" />
        <KpiTile label="Token ước lượng" value={`${tokensK} k`} />
      </div>
      <p className="sd-note">6 việc con, thời lượng giả định (giây). Mỗi worker cần thêm ~3 k token để nhận lại context.</p>
    </div>
  );
}

export function LessonSimulation({ demo }: { demo: DemoType }) {
  switch (demo) {
    case "napkin":
      return <NapkinCalculator />;
    case "latency":
      return <LatencyLadder />;
    case "journey":
      return <ScaleJourney />;
    case "queue":
      return <QueueBacklogSim />;
    case "limiter":
      return <RateLimiterSim />;
    case "replica":
      return <ReplicationSim />;
    case "lb":
      return <LoadBalancerSim />;
    case "cache":
      return <CacheHitSim />;
    case "hash":
      return <HashRing />;
    case "loop":
      return <AgentLoop />;
    case "layers":
      return <ArchitectureLayers />;
    case "rag":
      return <RagPipeline />;
    case "multi":
      return <OrchestrationCompare />;
  }
}
