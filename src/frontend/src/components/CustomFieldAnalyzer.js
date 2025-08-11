import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./JobList.css";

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

function isValidDate(date) {
  return !isNaN(new Date(date).getTime());
}

function CustomFieldAnalyzer() {
  const [jobs, setJobs] = useState([]);
  const [filteredJobs, setFilteredJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [fieldName, setFieldName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    const fetchJobs = async () => {
      setLoading(true);
      setError(null);
      try {
        const response = await fetch("http://127.0.0.1:8000/fetch/results");
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }
        const data = await response.json();
        setJobs(data);
        setFilteredJobs(data);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchJobs();
  }, []);

  useEffect(() => {
    let filtered = jobs;

    if (startDate) {
      const start = startOfDay(new Date(startDate));
      filtered = filtered.filter(
        (job) => isValidDate(job.created) && new Date(job.created) >= start
      );
    }

    if (endDate) {
      const end = endOfDay(new Date(endDate));
      filtered = filtered.filter(
        (job) => isValidDate(job.created) && new Date(job.created) <= end
      );
    }

    setFilteredJobs(filtered);
  }, [jobs, startDate, endDate]);

  const handleStartAnalysis = async () => {
    if (!fieldName || filteredJobs.length === 0) {
      alert("Wpisz nazwę pola i upewnij się, że istnieją przefiltrowane zgłoszenia.");
      return;
    }

    const payload = {
      field_to_analyze: fieldName,
      issue_keys: filteredJobs.map((job) => job.issue_key),
    };

    try {
      const res = await fetch("http://127.0.0.1:8000/analyze-field", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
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
      <p>
        <strong>Podaj pole do analizy:</strong>
      </p>
      <input
        type="text"
        className="analysis-input"
        value={fieldName}
        onChange={(e) => setFieldName(e.target.value)}
        placeholder="np. analiza ryzyka"
      />
      <button
        className="joblist-button"
        onClick={handleStartAnalysis}
        disabled={!fieldName || filteredJobs.length === 0}
      >
        Uruchom analizę
      </button>

      <hr />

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

      <hr />

      {loading ? (
        <p>Ładowanie zgłoszeń...</p>
      ) : error ? (
        <p className="joblist-error">Błąd: {error}</p>
      ) : filteredJobs.length === 0 ? (
        <p>Brak zgłoszeń po zastosowaniu filtrów.</p>
      ) : (
        <ul className="joblist-ul">
          {filteredJobs.map((job) => (
              <li key={job.issue_key} className="joblist-li">
                <strong>Issue key:</strong> {job.issue_key}
                <br/>
                <strong>Data utworzenia:</strong> {' '}
                {new Date(job.created).toLocaleString("pl-PL", {timeZone: "Europe/Warsaw"})}<br/>
                <strong>Status:</strong>{" "}
                <span className={`status-${job.status.replace("_", "-")}`}>
                {job.status}
              </span>
                <br/>
                <strong>Aktualizacja:</strong>{" "}
                {new Date(job.updated_at + "Z").toLocaleString("pl-PL", {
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