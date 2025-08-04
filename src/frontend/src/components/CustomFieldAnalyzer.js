import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./JobList.css"; // używamy istniejących styli

function CustomFieldAnalyzer() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedJobIds, setSelectedJobIds] = useState([]);
  const [fieldName, setFieldName] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    fetch("http://127.0.0.1:8000/fetch")
      .then((res) => res.json())
      .then(setJobs)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const toggleJobSelection = (jobId) => {
    setSelectedJobIds((prev) =>
      prev.includes(jobId)
        ? prev.filter((id) => id !== jobId)
        : [...prev, jobId]
    );
  };

  const handleStartAnalysis = async () => {
    if (!fieldName || selectedJobIds.length === 0) {
      alert("Wpisz nazwę pola i wybierz przynajmniej jedno zgłoszenie.");
      return;
    }

    try {
      const res = await fetch("http://127.0.0.1:8000/analyze-field", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          field_to_analyze: fieldName,
          job_ids: selectedJobIds,
        }),
      });

      const data = await res.json();

      const pollInterval = setInterval(async () => {
        const pollRes = await fetch(
          `http://127.0.0.1:8000/analyze-field-status/${data.task_id}`
        );
        const pollData = await pollRes.json();

        if (pollData.status === "SUCCESS") {
          clearInterval(pollInterval);
          navigate("/custom-field-analyses");
        } else if (pollData.status === "FAILURE") {
          clearInterval(pollInterval);
          alert("Analiza nie powiodła się.");
        }
      }, 2000);
    } catch (err) {
      alert("Błąd podczas uruchamiania analizy: " + err.message);
    }
  };

  return (
    <div>
      <p><strong>Podaj pole do analizy:</strong></p>
      <input
        type="text"
        className="analysis-input"
        value={fieldName}
        onChange={(e) => setFieldName(e.target.value)}
        placeholder="np. customfield_12345"
      />
      <button
        className="joblist-button"
        onClick={handleStartAnalysis}
        disabled={!fieldName || selectedJobIds.length === 0}
      >
        Uruchom analizę
      </button>

      <hr />

      <h3>Wybierz zgłoszenia do analizy:</h3>

      {loading ? (
        <p>Ładowanie zgłoszeń...</p>
      ) : error ? (
        <p className="joblist-error">Błąd: {error}</p>
      ) : (
        <ul className="joblist-ul">
          {jobs.map((job) => (
            <li key={job.id} className="joblist-li">
              <input
                type="checkbox"
                checked={selectedJobIds.includes(job.id)}
                onChange={() => toggleJobSelection(job.id)}
              />
              <strong>ID:</strong> {job.id}
              <br />
              <strong>Status:</strong>{" "}
              <span className={`status-${job.status.replace("_", "-")}`}>
                {job.status}
              </span>
              <br />
              <strong>Utworzono:</strong>{" "}
              {new Date(job.created_at + "Z").toLocaleString("pl-PL", {
                timeZone: "Europe/Warsaw",
              })}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default CustomFieldAnalyzer;
