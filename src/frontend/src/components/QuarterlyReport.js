import React, { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./QuarterlyReport.css";

function QuarterlyReport() {
  const [rows, setRows] = useState([]); // spłaszczone epiki z metrykami
  const [teamSprints, setTeamSprints] = useState({}); // { [team]: string[] }
  const [meta, setMeta] = useState(null);
  const [rawPayload, setRawPayload] = useState(null); // CAŁA odpowiedź /quarterly do eksportu
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [jiraBase, setJiraBase] = useState("");

  // ---- modal szczegółów ----
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [detailsError, setDetailsError] = useState(null);
  const [details, setDetails] = useState(null); // payload z /quarterly/details

  const navigate = useNavigate();

  const formatSeconds = (sec) => {
    const s = Number(sec) || 0;
    const days = Math.floor(s / 86400);
    const hours = Math.floor((s % 86400) / 3600);
    const mins = Math.floor((s % 3600) / 60);
    return `${days}d ${hours}h ${mins}m`;
  };

  const formatInt = (n) =>
    new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 0 }).format(
      Number(n || 0)
    );

  const formatSP = (n) =>
    new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 1 }).format(
      Number(n || 0)
    );

  const formatDate = (s) => {
    if (!s) return "—";
    const ymd = String(s).slice(0, 10); // "YYYY-MM-DD"
    const [y, m, d] = ymd.split("-");
    return y && m && d ? `${d}-${m}-${y}` : "—";
  };

  const prettySprintName = (name, team) => {
    if (!name) return "";
    const t = String(team || "").trim();
    let n = String(name).trim();
    // jeśli nazwa sprintu kończy się nazwą teamu (np. "... Oreo"), utnij to
    if (t && n.toLowerCase().endsWith(t.toLowerCase())) {
      n = n.slice(0, -t.length).trim();
    }
    // zredukuj wielokrotne spacje
    n = n.replace(/\s{2,}/g, " ");
    return n;
  };

  const loadReportData = () => {
    if (!startDate || !endDate) {
      setError("Proszę podać zakres dat.");
      return;
    }
    setError(null);
    setLoading(true);
    setRows([]);
    setTeamSprints({});
    setMeta(null);
    setRawPayload(null);

    fetch(
      `http://127.0.0.1:8000/quarterly?date_from=${startDate}&date_to=${endDate}`
    )
      .then((res) => {
        if (!res.ok) throw new Error(`Błąd serwera: ${res.status}`);
        return res.json();
      })
      .then((data) => {
        // zapisz CAŁY payload do późniejszego eksportu
        setRawPayload(data);
        setJiraBase(String(data?.jira_base_url || "").replace(/\/+$/, ""));

        const teams = data?.teams || {};
        const out = [];
        const sprintsByTeam = {};

        Object.entries(teams).forEach(([teamName, teamObj]) => {
          sprintsByTeam[teamName] = (teamObj?.sprints || []).map(String);

          const epics = teamObj?.epics || [];
          epics.forEach((e) => {
            const m = e?.metrics || {};
            out.push({
              team: teamName,
              epicKey: String(e?.key ?? ""),
              epicTitle: String(e?.summary ?? ""),
              epicStatus: String(e?.status ?? ""),
              created: e?.created || null,
              updated: e?.updated || null,
              storyPoints: Number(m?.story_points ?? 0),
              timeSpentSec: Number(m?.time_spent_seconds ?? 0),
              tasks: Number(m?.tasks ?? 0),
              bugs: Number(m?.bugs ?? 0),
            });
          });
        });

        setRows(out);
        setTeamSprints(sprintsByTeam);
        setMeta({
          board_id: data.board_id,
          date_from: data.date_from,
          date_to: data.date_to,
        });
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  const exportXlsx = async () => {
    if (!rawPayload) {
      setError("Brak danych do eksportu. Najpierw pobierz raport.");
      return;
    }
    setError(null);
    setExporting(true);
    try {
      const res = await fetch("http://127.0.0.1:8000/quarterly/export", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/csv",
        },
        body: JSON.stringify(rawPayload),
      });
      if (!res.ok) {
        const txt = await res.text();
        throw new Error(`Błąd eksportu: ${res.status} ${txt || ""}`);
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      const fname = `raport_${rawPayload.date_from}_${rawPayload.date_to}.xlsx`;
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.message || "Nie udało się wyeksportować SLXS.");
    } finally {
      setExporting(false);
    }
  };

  // pobranie szczegółów epika/INNE (modal)
  const openDetails = async (team, epicKey) => {
    if (!meta) return;
    setDetailsOpen(true);
    setDetailsLoading(true);
    setDetailsError(null);
    setDetails(null);

    const qs = new URLSearchParams({
      date_from: meta.date_from,
      date_to: meta.date_to,
      team: team,
      epic_key: epicKey,
      board_id: String(meta.board_id || ""),
    });

    try {
      const res = await fetch(
        `http://127.0.0.1:8000/quarterly/details?${qs.toString()}`
      );
      if (!res.ok) throw new Error(`Błąd szczegółów: ${res.status}`);
      const data = await res.json();
      setDetails(data);
    } catch (e) {
      setDetailsError(e.message || "Nie udało się pobrać szczegółów.");
    } finally {
      setDetailsLoading(false);
    }
  };

  // grupowanie epików po zespołach + sortowanie (INNE na końcu)
  const rowsByTeam = useMemo(() => {
    const map = new Map();
    for (const r of rows) {
      if (!map.has(r.team)) map.set(r.team, []);
      map.get(r.team).push(r);
    }
    for (const [, list] of map) {
      list.sort((a, b) => {
        const aInne = a.epicKey === "INNE";
        const bInne = b.epicKey === "INNE";
        if (aInne !== bInne) return aInne ? 1 : -1; // INNE na końcu
        return a.epicTitle.localeCompare(b.epicTitle, "pl");
      });
    }
    return Array.from(map.entries()).sort(([a], [b]) =>
      a.localeCompare(b, "pl")
    );
  }, [rows]);

  // sumy per team (łącznie)
  const teamTotals = useMemo(() => {
    const m = new Map();
    for (const r of rows) {
      if (!m.has(r.team)) {
        m.set(r.team, {
          storyPoints: 0,
          timeSpentSec: 0,
          tasks: 0,
          bugs: 0,
        });
      }
      const t = m.get(r.team);
      t.storyPoints += r.storyPoints;
      t.timeSpentSec += r.timeSpentSec;
      t.tasks += r.tasks;
      t.bugs += r.bugs;
    }
    return m;
  }, [rows]);

  // prościutki modal (inline styles, żeby nie dotykać CSS)
  const Modal = ({ open, onClose, children, title }) => {
    if (!open) return null;
    return (
      <div
        style={{
          position: "fixed",
          inset: 0,
          background: "rgba(0,0,0,0.45)",
          zIndex: 9999,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: 16,
        }}
        onClick={onClose}
      >
        <div
          style={{
            background: "#fff",
            borderRadius: 12,
            width: "min(1100px, 96vw)",
            maxHeight: "90vh",
            overflow: "auto",
            boxShadow: "0 10px 30px rgba(0,0,0,.2)",
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <div
            style={{
              padding: "16px 20px",
              borderBottom: "1px solid #e5e7eb",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              position: "sticky",
              top: 0,
              background: "#fff",
              zIndex: 1,
            }}
          >
            <h3 style={{ margin: 0, fontSize: 18 }}>{title}</h3>
            <button className="btn-primary" onClick={onClose}>
              Zamknij
            </button>
          </div>
          <div style={{ padding: 20 }}>{children}</div>
        </div>
      </div>
    );
  };

  return (
    <>
      <div className="page-actions">
        <button className="top-left-nav-button" onClick={() => navigate("/")}>
          Strona główna
        </button>
      </div>

      <div className="dashboard-container">
        <h1 className="dashboard-heading">Raport</h1>

        {/* Filtry */}
        <div className="filters-container">
          <label htmlFor="start-date">Data początkowa:</label>
          <input
            type="date"
            id="start-date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="filter-select"
          />
          <label htmlFor="end-date">Data końcowa:</label>
          <input
            type="date"
            id="end-date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="filter-select"
          />

          {/* Dwa przyciski obok siebie, ten sam styl */}
          <div style={{ display: "flex", gap: 8 }}>
            <button
              onClick={loadReportData}
              className="btn-primary"
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="btn-spinner" aria-hidden="true"></span>
                  Ładowanie...
                </>
              ) : (
                "Generuj raport"
              )}
            </button>

            <button
              onClick={exportXlsx}
              className="btn-primary"
              disabled={loading || exporting || !rawPayload}
              title={!rawPayload ? "Najpierw pobierz raport" : "Eksportuj do CSV"}
            >
              {exporting ? (
                <>
                  <span className="btn-spinner" aria-hidden="true"></span>
                  Eksportuję...
                </>
              ) : (
                "Eksport XLSX"
              )}
            </button>
          </div>
        </div>

        {/* Meta */}
        {meta && (
          <div className="report-meta">
            Zakres: <strong>{meta.date_from}</strong> →{" "}
            <strong>{meta.date_to}</strong> | Board:{" "}
            <strong>{meta.board_id}</strong>
          </div>
        )}

        {/* Tabela / sekcje */}
        {loading ? (
          <div className="loading-center">
            <div className="spinner spinner-lg" role="status" aria-label="Ładowanie…"></div>
            <div className="loading-text">Ładowanie…</div>
          </div>
        ) : error ? (
          <div className="dashboard-error">Błąd: {error}</div>
        ) : rows.length === 0 ? (
          <div className="no-report">Brak danych do wyświetlenia.</div>
        ) : (
          <div className="table-scroll-wrap">
            {rowsByTeam.map(([team, list]) => {
              const sprints = teamSprints[team] || [];
              const tot = teamTotals.get(team) || {};
              return (
                <section className="team-section" key={team}>
                  <div className="team-title">
                    <span className="team-badge">{team}</span>
                  </div>

                  {/* Sprinty tego zespołu w zakresie */}
                  {sprints.length > 0 && (
                    <div className="sprint-badges">
                      {sprints.map((name, i) => (
                        <span
                          className="team-badge sprint-badge"
                          key={`${team}-sprint-${i}`}
                        >
                          {prettySprintName(name, team)}
                        </span>
                      ))}
                    </div>
                  )}

                  <table className="dashboard-table quarterly-table">
                    <thead>
                      <tr>
                        <th style={{ minWidth: 120 }}>Epic Key</th>
                        <th style={{ minWidth: 280 }}>Tytuł epika</th>
                        <th style={{ minWidth: 140 }}>Status</th>
                        <th style={{ minWidth: 120 }}>Utworzono</th>
                        <th style={{ minWidth: 120 }}>Zaktualizowano</th>
                        <th className="num" style={{ minWidth: 120 }}>
                          Story Points
                        </th>
                        <th className="num" style={{ minWidth: 140 }}>
                          Czas (spędzony)
                        </th>
                        <th className="num" style={{ minWidth: 100 }}>
                          Zadania
                        </th>
                        <th className="num" style={{ minWidth: 100 }}>
                          Błędy
                        </th>
                        <th style={{ minWidth: 120 }}></th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.map((r, idx) => (
                        <tr key={`${team}-${r.epicKey}-${idx}`}>
                          <td className="mono" title={r.epicKey}>
                            {r.epicKey && r.epicKey !== "INNE" && jiraBase ? (
                              <a
                                href={`${jiraBase.replace(
                                  /\/+$/,
                                  ""
                                )}/browse/${r.epicKey}`}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                {r.epicKey}
                              </a>
                            ) : (
                              r.epicKey || "—"
                            )}
                          </td>
                          <td title={r.epicTitle}>{r.epicTitle || "—"}</td>
                          <td>{r.epicStatus || "—"}</td>
                          <td>{formatDate(r.created)}</td>
                          <td>{formatDate(r.updated)}</td>
                          <td className="num">{formatSP(r.storyPoints)}</td>
                          <td className="num">{formatSeconds(r.timeSpentSec)}</td>
                          <td className="num">{formatInt(r.tasks)}</td>
                          <td className="num">{formatInt(r.bugs)}</td>
                          <td>
                            <button
                              className="btn-primary"
                              onClick={() => openDetails(team, r.epicKey)}
                              title="Szczegóły epika / kubełka INNE"
                            >
                              Szczegóły
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    <tfoot>
                      <tr className="totals-row">
                        <td colSpan={5}>Łącznie ({team})</td>
                        <td className="num">{formatSP(tot.storyPoints)}</td>
                        <td className="num">{formatSeconds(tot.timeSpentSec)}</td>
                        <td className="num">{formatInt(tot.tasks)}</td>
                        <td className="num">{formatInt(tot.bugs)}</td>
                        <td></td>
                      </tr>
                    </tfoot>
                  </table>
                </section>
              );
            })}
          </div>
        )}
      </div>

      {/* MODAL SZCZEGÓŁÓW */}
      <Modal
        open={detailsOpen}
        onClose={() => {
          setDetailsOpen(false);
          setDetails(null);
          setDetailsError(null);
        }}
        title={
          details
            ? `Szczegóły • ${details.team} • ${
                details.epic_key === "INNE"
                  ? "INNE"
                  : `${details.epic?.key || ""} — ${details.epic?.summary || ""}`
              }`
            : "Szczegóły"
        }
      >
        {detailsLoading ? (
          <div className="loading-center" style={{ padding: 12 }}>
            <div className="spinner spinner-lg" role="status" aria-label="Ładowanie szczegółów…"></div>
            <div className="loading-text">Ładowanie szczegółów…</div>
          </div>
        ) : detailsError ? (
          <div className="dashboard-error">{detailsError}</div>
        ) : !details ? (
          <div>Brak danych.</div>
        ) : (
          <>
            {/* sprinty z zakresu (dla wizualnej spójności z głównym widokiem) */}
            {Array.isArray(details.sprints) && details.sprints.length > 0 && (
              <div className="sprint-badges" style={{ marginBottom: 12 }}>
                {details.sprints.map((name, i) => (
                  <span className="team-badge sprint-badge" key={`d-s-${i}`}>
                    {prettySprintName(name, details.team)}
                  </span>
                ))}
              </div>
            )}

            {/* podsumowania EPIC vs TASKS */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: 12,
                marginBottom: 16,
              }}
            >
              <div className="card">
                <div className="card-title">EPIC (tylko epik)</div>
                <div className="card-body">
                  <div>Story Points: <strong>{formatSP(details.split?.epic?.story_points)}</strong></div>
                  <div>Czas (spędzony): <strong>{formatSeconds(details.split?.epic?.time_spent_seconds)}</strong></div>
                  <div>Zadania: <strong>{formatInt(details.split?.epic?.tasks)}</strong></div>
                  <div>Błędy: <strong>{formatInt(details.split?.epic?.bugs)}</strong></div>
                </div>
              </div>
              <div className="card">
                <div className="card-title">TASKS (zadania w epiku / INNE)</div>
                <div className="card-body">
                  <div>Story Points: <strong>{formatSP(details.split?.tasks?.story_points)}</strong></div>
                  <div>Czas (spędzony): <strong>{formatSeconds(details.split?.tasks?.time_spent_seconds)}</strong></div>
                  <div>Zadania: <strong>{formatInt(details.split?.tasks?.tasks)}</strong></div>
                  <div>Błędy: <strong>{formatInt(details.split?.tasks?.bugs)}</strong></div>
                </div>
              </div>
            </div>

            {/* lista root-tasków */}
            <div style={{ marginTop: 6 }}>
              <h4 style={{ marginTop: 0, marginBottom: 8 }}>Składowe (root-taski)</h4>
              {(!details.items || details.items.length === 0) ? (
                <div>Brak pozycji do wyświetlenia.</div>
              ) : (
                <div className="table-scroll-wrap">
                  <table className="dashboard-table">
                    <thead>
                      <tr>
                        <th style={{ minWidth: 120 }}>Key</th>
                        <th style={{ minWidth: 320 }}>Tytuł</th>
                        <th style={{ minWidth: 140 }}>Typ</th>
                        <th className="num" style={{ minWidth: 120 }}>SP</th>
                        <th className="num" style={{ minWidth: 140 }}>Czas</th>
                        <th className="num" style={{ minWidth: 100 }}>Zadania</th>
                        <th className="num" style={{ minWidth: 100 }}>Błędy</th>
                      </tr>
                    </thead>
                    <tbody>
                      {details.items.map((it, i) => (
                        <tr key={`item-${i}`}>
                          <td className="mono">
                            {jiraBase ? (
                              <a
                                href={`${jiraBase}/browse/${it.key}`}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                {it.key}
                              </a>
                            ) : (
                              it.key
                            )}
                          </td>
                          <td title={it.summary || ""}>{it.summary || "—"}</td>
                          <td>{it.issue_type || (it.is_bug ? "Bug" : "—")}</td>
                          <td className="num">{formatSP(it.metrics?.story_points)}</td>
                          <td className="num">{formatSeconds(it.metrics?.time_spent_seconds)}</td>
                          <td className="num">{formatInt(it.metrics?.tasks)}</td>
                          <td className="num">{formatInt(it.metrics?.bugs)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </>
        )}
      </Modal>
    </>
  );
}

export default QuarterlyReport;
