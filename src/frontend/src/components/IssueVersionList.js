import React, { useEffect, useState } from "react";
import { useNavigate } from 'react-router-dom';
import "./IssueVersionList.css"; // Plik stylów dostosowany do Twojej aplikacji

// Funkcja pomocnicza sprawdzająca poprawność daty
function isValidDate(date) {
  return !isNaN(new Date(date).getTime());
}

function IssueVersionList() {
  const [issues, setIssues] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  // Pobieranie danych z endpointa przy pierwszym renderowaniu komponentu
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
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchIssues();
  }, []);

  // Renderowanie komponentu
  return (
    <div className="joblist-container">
      <button
        className="top-left-nav-button"
        onClick={() => navigate('/')}
      >
        Strona główna
      </button>

      <h1>Lista zgłoszeń z ostatnimi commitami</h1>

      {loading ? (
        <p>Ładowanie danych...</p>
      ) : error ? (
        <p className="joblist-error">Błąd: {error}</p>
      ) : (
        <table className="joblist-table">
          <thead>
            <tr>
              <th>Issue Key</th>
              <th>Last Commit Date</th>
              <th>FCC Cross-Projects Version</th>
            </tr>
          </thead>
          <tbody>
            {issues.map((issue) => (
              <tr key={issue.key}>
                <td>{issue.key}</td>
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