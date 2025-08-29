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
    return (y && m && d) ? `${d}-${m}-${y}` : "—";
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
              {loading ? "Ładowanie..." : "Generuj raport"}
            </button>

            <button
              onClick={exportXlsx}
              className="btn-primary"
              disabled={loading || exporting || !rawPayload}
              title={!rawPayload ? "Najpierw pobierz raport" : "Eksportuj do CSV"}
            >
              {exporting ? "Eksportuję..." : "Eksport XLSX"}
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
          <div className="loading-spinner">Ładowanie…</div>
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
                        <span className="team-badge sprint-badge" key={`${team}-sprint-${i}`}>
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
                      </tr>
                    </thead>
                    <tbody>
                      {list.map((r, idx) => (
                          <tr key={`${team}-${r.epicKey}-${idx}`}>
                            <td className="mono" title={r.epicKey}>
                              {r.epicKey && r.epicKey !== "INNE" && jiraBase ? (
                                  <a
                                      href={`${jiraBase.replace(/\/+$/, "")}/browse/${r.epicKey}`}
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
                      </tr>
                    </tfoot>
                  </table>
                </section>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}

export default QuarterlyReport;
