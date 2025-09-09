import React, { useEffect, useState, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import './JobList.css';

function JobList() {
  const [results, setResults] = useState([]);
  const [filteredResults, setFilteredResults] = useState([]); // Dane po filtrowaniu
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [jql, setJql] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [taskId, setTaskId] = useState(null);
  const [jobStatus, setJobStatus] = useState(null);
  const [polling, setPolling] = useState(false);
  const [progress, setProgress] = useState(0);

  // Filtry dat
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  // Eksport „Pobierz wszystko” (ZIP z pojedynczymi plikami)
  const [exportingAll, setExportingAll] = useState(false);
  const [exportXlsx, setExportXlsx] = useState(true);
  const [exportGraph, setExportGraph] = useState(false);

  // Eksport „Agreguj wszystko” (jeden XLSX)
  const [aggregatingAll, setAggregatingAll] = useState(false);

  // UI
  const [uiError, setUiError] = useState(null);

  const navigate = useNavigate();

  const loadResults = () => {
    setLoading(true);
    fetch('http://127.0.0.1:8000/fetch/results')
      .then(res => res.json())
      .then(data => {
        setResults(data);
        setFilteredResults(data);
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadResults();
  }, []);

  useEffect(() => {
    if (!polling || !taskId) return;

    const interval = setInterval(async () => {
      try {
        const res = await fetch(`http://127.0.0.1:8000/fetch/${taskId}`);
        if (!res.ok) throw new Error(`Fetch status failed with status ${res.status}`);

        const json = await res.json();
        setJobStatus(json.status);

        if (json.status === "PROGRESS" || json.status === "STARTED") {
          setProgress(json.result?.progress ?? 0);
        } else if (json.status === 'SUCCESS' || json.status === 'FAILURE') {
          clearInterval(interval);
          setPolling(false);

          if (json.status === "SUCCESS") {
            loadResults();
          } else {
            let msg = 'Wystąpił nieznany błąd.';
            const raw = Array.isArray(json.result) ? json.result[0] : json.result;

            try {
              const jsonStart = raw.indexOf('{');
              if (jsonStart !== -1) {
                const jsonString = raw.slice(jsonStart);
                const parsed = JSON.parse(jsonString);
                if (parsed.errorMessages?.length) {
                  msg = parsed.errorMessages.join('\n');
                } else {
                  msg = raw;
                }
              } else {
                msg = raw;
              }
            } catch {
              msg = raw;
            }

            setSubmitError(msg);
          }
        }
      } catch (err) {
        clearInterval(interval);
        setPolling(false);
        setSubmitError(err.message);
      }
    }, 1000);

    return () => clearInterval(interval);
  }, [polling, taskId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    setTaskId(null);
    setJobStatus(null);
    setProgress(0);

    try {
      const res = await fetch('http://127.0.0.1:8000/fetch?limit=100&output_type=console', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(jql),
      });
      if (!res.ok) throw new Error(`Błąd serwera: ${res.status}`);
      const data = await res.json();
      setTaskId(data.task_id);
      setJobStatus('created');
      setPolling(true);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const startOfDay = (date) => {
    const newDate = new Date(date);
    newDate.setHours(0, 0, 0, 0);
    return newDate;
  };

  const endOfDay = (date) => {
    const newDate = new Date(date);
    newDate.setHours(23, 59, 59, 999);
    return newDate;
  };

  const applyFilters = useCallback(() => {
    if (!results || results.length === 0) return;

    const updatedResults = results.map(item => ({
      ...item,
      created: new Date(item.created),
    }));

    let filtered = updatedResults;

    if (startDate) {
      const start = startOfDay(new Date(startDate));
      filtered = filtered.filter((item) => item.created >= start);
    }

    if (endDate) {
      const end = endOfDay(new Date(endDate));
      filtered = filtered.filter((item) => item.created <= end);
    }

    setFilteredResults(filtered);
  }, [results, startDate, endDate]);

  useEffect(() => {
    applyFilters();
  }, [applyFilters]);

  // ===== Pobierz wszystko (ZIP) =====
  const handleDownloadAll = async () => {
    setUiError(null);

    const keys = (filteredResults || []).map(r => r.issue_key).filter(Boolean);
    const types = [
      ...(exportXlsx ? ['xlsx'] : []),
      ...(exportGraph ? ['graph'] : []),
    ];

    if (keys.length === 0) {
      setUiError("Brak zadań po filtrach — nie ma co eksportować.");
      return;
    }
    if (types.length === 0) {
      setUiError("Wybierz co najmniej jeden typ eksportu (XLSX lub Graph).");
      return;
    }

    setExportingAll(true);
    try {
      const res = await fetch('http://127.0.0.1:8000/fetch/export/all', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          issue_keys: keys,
          types,
          filename: `export_${keys.length}_issues.zip`,
        }),
      });

      if (!res.ok) {
        const txt = await res.text();
        throw new Error(`Błąd eksportu: ${res.status} ${txt || ''}`);
      }

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `export_${keys.length}_issues.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setUiError(e.message || "Nie udało się pobrać ZIP-a.");
    } finally {
      setExportingAll(false);
    }
  };

  // ===== Agreguj wszystko (jeden XLSX) =====
  const handleAggregateAll = async () => {
    setUiError(null);

    const keys = (filteredResults || []).map(r => r.issue_key).filter(Boolean);
    if (keys.length === 0) {
      setUiError("Brak zadań po filtrach — nie ma co agregować.");
      return;
    }

    setAggregatingAll(true);
    try {
      const fileN = `aggregate_${keys.length}_issues.xlsx`;
      const res = await fetch('http://127.0.0.1:8000/fetch/export/aggregate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          issue_keys: keys,
          filename: fileN,
        }),
      });

      if (!res.ok) {
        const txt = await res.text();
        throw new Error(`Błąd agregacji: ${res.status} ${txt || ''}`);
      }

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fileN;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setUiError(e.message || "Nie udało się pobrać XLSX.");
    } finally {
      setAggregatingAll(false);
    }
  };

  return (
    <div className="joblist-container">
      <button
        className="top-left-nav-button"
        onClick={() => navigate('/')}
      >
        Strona główna
      </button>

      <h2>Nowe fetchowanie z JQL</h2>
      <form onSubmit={handleSubmit} className="joblist-form">
        <textarea
          value={jql}
          onChange={e => setJql(e.target.value)}
          placeholder="Wpisz JQL"
          rows={4}
          className="joblist-textarea"
          required
          disabled={submitting}
        />
        <br />
        <button
          type="submit"
          disabled={submitting}
          className={`joblist-button ${submitting ? 'disabled' : ''}`}
        >
          {submitting ? 'Wysyłanie...' : 'Fetchuj'}
        </button>
      </form>

      {submitError && (
        <p className="joblist-error">
          <strong>Błąd:</strong> {submitError}
        </p>
      )}

      {taskId && (
        <div className="joblist-task-status">
          <p><strong>Task ID:</strong> {taskId}</p>
          <p><strong>Status:</strong> {jobStatus}</p>

          {(jobStatus === "PROGRESS" || jobStatus === "STARTED") && (
            <>
              <div className="progress-bar-bg">
                <div
                  className="progress-bar-fill"
                  style={{ width: `${progress}%` }}
                >
                  {progress}%
                </div>
              </div>
              <p className="joblist-waiting">Proszę czekać...</p>
            </>
          )}

          {jobStatus === "PENDING" && (
            <p className="joblist-waiting-pending">Zadanie w kolejce...</p>
          )}
        </div>
      )}

      <hr />

      {/* Filtry */}
      <div className="filters-container">
        <div className="filter-group">
          <label htmlFor="start-date">Data początkowa:</label>
          <input
            type="date"
            id="start-date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="filter-date"
          />
        </div>

        <div className="filter-group">
          <label htmlFor="end-date">Data końcowa:</label>
          <input
            type="date"
            id="end-date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="filter-date"
          />
        </div>
      </div>

            {/* Panel eksportu – działa na PRZEFILTROWANYCH wynikach */}
      <div className="bulk-export-panel">
        <div className="bulk-export-row">
          <strong>Eksport przefiltrowanych zadań:</strong>
          <span style={{ marginLeft: 8 }}>
            Widoczne: <strong>{filteredResults.length}</strong>
          </span>
        </div>

        <div className="bulk-export-row bulk-export-actions">
          {/* Pobierz wszystko (ZIP) */}
          <label>
            <input
              type="checkbox"
              checked={exportXlsx}
              onChange={(e) => setExportXlsx(e.target.checked)}
            />
            &nbsp;XLSX
          </label>
          <label>
            <input
              type="checkbox"
              checked={exportGraph}
              onChange={(e) => setExportGraph(e.target.checked)}
            />
            &nbsp;Graf (PNG)
          </label>

          <button
            className="joblist-button"
            onClick={handleDownloadAll}
            disabled={
              exportingAll ||
              filteredResults.length === 0 ||
              (!exportXlsx && !exportGraph)
            }
            title={
              filteredResults.length === 0
                ? "Najpierw ustaw filtry (lub pobierz/odśwież listę)."
                : (!exportXlsx && !exportGraph ? "Wybierz rodzaj pliku do eksportu." : "Pobierz ZIP z plikami")
            }
          >
            {exportingAll ? 'Eksportuję...' : 'Pobierz wszystko (ZIP)'}
          </button>

          {/* Agreguj wszystko (XLSX) */}
          <button
            className="joblist-button"
            onClick={handleAggregateAll}
            disabled={aggregatingAll || filteredResults.length === 0}
            title={
              filteredResults.length === 0
                ? "Najpierw ustaw filtry (lub pobierz/odśwież listę)."
                : "Jeden plik XLSX z wszystkimi zadaniami (Issues + Transitions)."
            }
          >
            {aggregatingAll ? 'Agreguję…' : 'Agreguj wszystko (XLSX)'}
          </button>
        </div>

        {uiError && (
          <div className="joblist-error" style={{ marginTop: 8 }}>
            <strong>Błąd:</strong> {uiError}
          </div>
        )}
      </div>

      <h1>Lista zgłoszeń</h1>
      {loading ? (
        <div>Ładowanie danych...</div>
      ) : error ? (
        <div className="joblist-error">Błąd: {error}</div>
      ) : (
        <ul className="joblist-ul">
          {filteredResults.map(result => (
            <li key={result.issue_key} className="joblist-li">
              <strong>Issue Key:</strong> {result.issue_key}<br />
              <strong>Data utworzenia:</strong>{' '}
              {new Date(result.created).toLocaleString("pl-PL", { timeZone: "Europe/Warsaw" })}<br />
              <strong>Status:</strong> {result.status}<br />
              <strong>Aktualizacja:</strong>{' '}
              {new Date(result.updated_at + "Z").toLocaleString("pl-PL", { timeZone: "Europe/Warsaw" })}<br />
              <Link to={`/issue/${result.issue_key}`} className="joblist-link">
                Zobacz dane
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default JobList;
