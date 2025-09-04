import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import './JobDetails.css';

function JobDetails() {
  const { issueKey } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch(`http://127.0.0.1:8000/fetch/result/${issueKey}`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`);
        return res.json();
      })
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [issueKey]);

  const handleExportCSV = async () => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/fetch/${issueKey}/export/csv`);
      if (!response.ok) {
        alert('Błąd podczas eksportu CSV');
        return;
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wynik_${issueKey}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert('Wystąpił błąd przy pobieraniu XLSX');
      console.error(err);
    }
  };

  const handleExportGraph = async () => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/fetch/${issueKey}/export/graph`);
      if (!response.ok) {
        alert('Błąd podczas eksportu grafu');
        return;
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wynik_${issueKey}.png`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert('Wystąpił błąd przy pobieraniu grafu');
      console.error(err);
    }
  };

  if (loading) return <div className="jobdetails-loading">Ładowanie szczegółów joba...</div>;
  if (error) return <div className="jobdetails-error">Błąd: {error}</div>;
  if (!data || Object.keys(data).length === 0) return <div className="jobdetails-empty">Brak danych.</div>;

  return (
    <div className="jobdetails-container">
      <h2 className="jobdetails-title">Wynik zgłoszenia: {issueKey}</h2>
      <Link to="/status-analyses" className="jobdetails-back-link">← Powrót</Link>

      <div className="jobdetails-controls">
        <button onClick={handleExportCSV} className="jobdetails-export-button">
          Eksportuj do XLSX
        </button>
        <button onClick={handleExportGraph} className="jobdetails-export-button">
          Eksportuj jako graf
        </button>
      </div>

      <ul className="jobdetails-list">
        <li className="jobdetails-item">
          <strong>{data.key}</strong> - {data.summary} <br />
            <em>Osoba przypisana:</em> {data.assignee || 'Brak'} <br />
            <em>Czas spędzony na tasku:</em> {data.full_time || 'N/A'} <br />
            <details className="jobdetails-details">
              <summary className="jobdetails-summary">Historia statusów</summary>
              <ul className="jobdetails-status-list">
                {data.status_history.map((entry, i) => (
                  <li key={i} className="jobdetails-status-item">
                    {entry.from_status} → {entry.to_status} <br />
                    <em>Data zmiany:</em> {new Date(entry.changed_at).toLocaleString()}<br />
                    <em>Czas spędzony na statusie:</em> {entry.time_spent}
                  </li>
                ))}
              </ul>
            </details>
            <hr className="jobdetails-divider" />
          </li>
      </ul>
    </div>
  );
}

export default JobDetails;
