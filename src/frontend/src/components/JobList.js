import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import './JobList.css';

function JobList() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [jql, setJql] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [taskId, setTaskId] = useState(null);
  const [jobStatus, setJobStatus] = useState(null);
  const [polling, setPolling] = useState(false);
  const [progress, setProgress] = useState(0);

  const navigate = useNavigate();

  useEffect(() => {
    fetch('http://127.0.0.1:8000/fetch')
      .then(res => res.json())
      .then(setJobs)
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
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
          setProgress(json.result?.progress || 0);
        } else if (json.status === 'SUCCESS' || json.status === 'FAILURE') {
          clearInterval(interval);
          setPolling(false);

          if (json.status === "SUCCESS") {
            const listRes = await fetch('http://127.0.0.1:8000/fetch');
            setJobs(await listRes.json());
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
    }, 2000);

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

      <h1>Lista Fetch Jobs</h1>
      {loading ? (
        <div>Ładowanie danych...</div>
      ) : error ? (
        <div className="joblist-error">Błąd: {error}</div>
      ) : (
        <ul className="joblist-ul">
          {jobs.map(job => (
            <li key={job.id} className="joblist-li">
              <strong>ID:</strong> {job.id}<br />
              <strong>Status:</strong>{' '}
              <span className={`status-${job.status.replace('_', '-')}`}>
                {job.status}
              </span>
              <br />
              <strong>Utworzono:</strong>{' '}
              {new Date(job.created_at + 'Z').toLocaleString("pl-PL", { timeZone: "Europe/Warsaw" })}
              <br />
              <Link to={`/job/${job.id}`} className="joblist-link">
                Zobacz wynik
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default JobList;
