import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./IssueVersionList.css";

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

function IssueVersionList() {
  const [issues, setIssues] = useState([]);
  const [filteredIssues, setFilteredIssues] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [startLastCommitDate, setStartLastCommitDate] = useState("");
  const [endLastCommitDate, setEndLastCommitDate] = useState("");
  const [newVersion, setNewVersion] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    const fetchIssues = async () => {
      setLoading(true);
      setError(null);
      try {
        const response = await fetch("http://127.0.0.1:8000/issues-version-list");
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }
        const data = await response.json();
        setIssues(data);
        setFilteredIssues(data);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchIssues();
  }, []);

  useEffect(() => {
    let filtered = issues;

    // Filter by created date
    if (startDate) {
      const start = startOfDay(new Date(startDate));
      filtered = filtered.filter((issue) => new Date(issue.created) >= start);
    }

    if (endDate) {
      const end = endOfDay(new Date(endDate));
      filtered = filtered.filter((issue) => new Date(issue.created) <= end);
    }

    // Filter by last commit date
    if (startLastCommitDate) {
      const startCommit = startOfDay(new Date(startLastCommitDate));
      filtered = filtered.filter(
        (issue) => isValidDate(issue.last_commit_date) && new Date(issue.last_commit_date) >= startCommit
      );
    }

    if (endLastCommitDate) {
      const endCommit = endOfDay(new Date(endLastCommitDate));
      filtered = filtered.filter(
        (issue) => isValidDate(issue.last_commit_date) && new Date(issue.last_commit_date) <= endCommit
      );
    }

    setFilteredIssues(filtered);
  }, [issues, startDate, endDate, startLastCommitDate, endLastCommitDate]);

  const handleUpdateAll = async () => {
    if (!newVersion.trim()) {
      alert("Wprowadź nową wersję FCC przed zatwierdzeniem!");
      return;
    }

    const payload = {
      issue_keys: filteredIssues.map((issue) => ({
        key: issue.key,
      })),
      fcc_cross_version: newVersion.trim(),
    };

    try {
      const response = await fetch("http://127.0.0.1:8000/update-version", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (response.ok) {
        alert("Pomyślnie zaktualizowano FCC wersję dla wszystkich zgłoszeń");
      } else {
        const message = await response.text();
        alert(`Błąd podczas aktualizacji: ${message}`);
      }
    } catch (error) {
      alert(`Wystąpił błąd: ${error.message}`);
    }
  };

  return (
    <div className="joblist-container">
      <button className="top-left-nav-button" onClick={() => navigate("/")}>
        Strona główna
      </button>

      <h1>Lista zgłoszeń z ostatnimi commitami</h1>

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

        <div className="filter-group">
          <label htmlFor="start-last-commit-date">Data początkowa (commit):</label>
          <input
            type="date"
            id="start-last-commit-date"
            value={startLastCommitDate}
            onChange={(e) => setStartLastCommitDate(e.target.value)}
            className="filter-date"
          />
        </div>

        <div className="filter-group">
          <label htmlFor="end-last-commit-date">Data końcowa (commit):</label>
          <input
            type="date"
            id="end-last-commit-date"
            value={endLastCommitDate}
            onChange={(e) => setEndLastCommitDate(e.target.value)}
            className="filter-date"
          />
        </div>

        <div className="filter-group">
          <label htmlFor="fcc-input">Nowa wersja FCC:</label>
          <div className="input-button-row">
            <input
              type="text"
              id="fcc-input"
              placeholder="np. 2025-11"
              value={newVersion}
              onChange={(e) => setNewVersion(e.target.value)}
              className="analysis-input"
            />
            <button
              className="joblist-button"
              onClick={handleUpdateAll}
              disabled={!newVersion.trim()}
            >
              Aktualizuj wszystko
            </button>
          </div>
        </div>
      </div>

      {loading ? (
        <p>Ładowanie danych...</p>
      ) : error ? (
        <p className="joblist-error">Błąd: {error}</p>
      ) : (
        <table className="joblist-table">
          <thead>
            <tr>
              <th>Issue Key</th>
              <th>Data utworzenia</th>
              <th>Data ostatniego commita</th>
              <th>FCC Cross-Projects Version</th>
            </tr>
          </thead>
          <tbody>
            {filteredIssues.map((issue) => (
              <tr key={issue.key}>
                <td>{issue.key}</td>
                <td>{new Date(issue.created).toLocaleString("pl-PL", { timeZone: "Europe/Warsaw" })}</td>
                <td>
                  {issue.last_commit_date && isValidDate(issue.last_commit_date)
                    ? new Date(issue.last_commit_date).toLocaleString("pl-PL", {
                        timeZone: "Europe/Warsaw",
                      })
                    : "Brak danych"}
                </td>
                <td>{issue.fcc_cross_version}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default IssueVersionList;