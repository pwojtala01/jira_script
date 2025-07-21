import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import './JobDetails.css';

function JobDetails() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch(`http://127.0.0.1:8000/fetch/${jobId}/result`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`);
        return res.json();
      })
      .then(setJob)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [jobId]);

  const handleExportCSV = async () => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/fetch/${jobId}/export/csv`);
      if (!response.ok) {
        alert('Błąd podczas eksportu CSV');
        return;
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wynik_${jobId}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert('Wystąpił błąd przy pobieraniu CSV');
      console.error(err);
    }
  };

  const handleExportGraph = async () => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/fetch/${jobId}/export/graph`);
      if (!response.ok) {
        alert('Błąd podczas eksportu grafu');
        return;
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wynik_${jobId}.zip`;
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
  if (!job || job.length === 0) return <div className="jobdetails-empty">Brak danych.</div>;

  return (
    <div className="jobdetails-container">
      <h2 className="jobdetails-title">Wynik joba: {jobId}</h2>
      <Link to="/" className="jobdetails-back-link">← Powrót</Link>

      <div className="jobdetails-controls">
        <button onClick={handleExportCSV} className="jobdetails-export-button">
          Eksportuj do CSV
        </button>
        <button onClick={handleExportGraph} className="jobdetails-export-button">
          Eksportuj jako graf
        </button>
      </div>

      <ul className="jobdetails-list">
        {job.map((issue, idx) => (
            <li key={idx} className="jobdetails-item">
            <strong>{issue.key}</strong> - {issue.summary} <br />
            <em>Osoba przypisana:</em> {issue.assignee || 'Brak'} <br />
            <em>Czas spędzony na tasku:</em> {issue.full_time || 'N/A'} <br />
            <details className="jobdetails-details">
              <summary className="jobdetails-summary">Historia statusów</summary>
              <ul className="jobdetails-status-list">
                {issue.status_history.map((entry, i) => (
                  <li key={i} className="jobdetails-status-item">
                    {entry.from_status} → {entry.to_status} <br />
                    <em>Data zmiany:</em> {new Date(entry.changed_at).toLocaleString()}<br />
                    <em>Czas spędzony na statusie (tym po prawej):</em> {entry.time_spent}
                  </li>
                ))}
              </ul>
            </details>
            <hr className="jobdetails-divider" />
          </li>
        ))}
      </ul>
    </div>
  );
}

export default JobDetails;
