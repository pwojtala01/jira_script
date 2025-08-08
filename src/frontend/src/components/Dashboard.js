import React, { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import './Dashboard.css'

function Dashboard() {
  const [dashboardData, setDashboardData] = useState([]);
  const [filteredData, setFilteredData] = useState([]); // Dane po filtrowaniu
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedClient, setSelectedClient] = useState(""); // Wybrany klient
  const [startDate, setStartDate] = useState(""); // Początkowa data
  const [endDate, setEndDate] = useState(""); // Końcowa data
  const [selectedProject, setSelectedProject] = useState(""); // Wybrany projekt

  const navigate = useNavigate();

  // Funkcja do załadowania danych z nowego endpointu
  const loadDashboardData = () => {
    setLoading(true);
    fetch("http://127.0.0.1:8000/dashboard-fetch-results")
      .then((res) => {
        if (!res.ok) {
          throw new Error(`Błąd serwera: ${res.status}`);
        }
        return res.json();
      })
      .then((data) => {
        setDashboardData(data);
        setFilteredData(data); // Domyślnie wyświetlamy wszystko
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDashboardData();
  }, []);

  const parseFullTime = (fullTime) => {
    const timePattern = /(\d+)\s+days?|\b(\d+)\s+hours?|\b(\d+)\s+minutes?/g;
    let totalMinutes = 0;

    let match = null;
    while ((match = timePattern.exec(fullTime)) !== null) {
      if (match[1]) {
        totalMinutes += parseInt(match[1]) * 1440; // Dni na minuty
      } else if (match[2]) {
        totalMinutes += parseInt(match[2]) * 60; // Godziny na minuty
      } else if (match[3]) {
        totalMinutes += parseInt(match[3]); // Minuty
      }
    }
    return totalMinutes;
  };

  const convertMinutesToReadableFormat = (minutes) => {
    const days = Math.floor(minutes / 1440); // Liczba dni
    const hours = Math.floor((minutes % 1440) / 60); // Liczba godzin
    const mins = Math.round(minutes % 60); // Reszta minut
    return `${days} days ${hours} hours ${mins} minutes`;
  };

  // Funkcja do pobierania dostępnych klientów (dynamiczna lista filtrów)
  const getUniqueClients = () => {
    const clients = dashboardData.map((item) => item.client || "Nieznany");
    return [...new Set(clients)]; // Usuwa duplikaty
  };

  const getUniqueProjects = () => {
    const projects = dashboardData.map((item) => item.project || "Nieznany"); // Pobiera unikalne projekty z `project`
    return [...new Set(projects)]; // Usuwa duplikaty
  };

  const getDashboardSummary = () => {
    const issuesPerClient = {};
    const totalTimeByClient = {};
    const reasonsByClient = {};

    filteredData.forEach((item) => {
      const client = item.client || "Nieznany";
      const fullTimeMinutes = parseFullTime(item.full_time) || 0;
      const reason = item.reason || "Brak przyczyny";

      issuesPerClient[client] = (issuesPerClient[client] || 0) + 1;
      totalTimeByClient[client] = (totalTimeByClient[client] || 0) + fullTimeMinutes;
      reasonsByClient[client] = reasonsByClient[client] || [];
      reasonsByClient[client].push(reason);
    });

    // Tworzymy tablicę podsumowania
    const summary = Object.keys(issuesPerClient).map((client) => {
      const totalIssues = issuesPerClient[client];
      const averageTimeMinutes = (totalTimeByClient[client] / totalIssues);
      const averageTimeFormatted = convertMinutesToReadableFormat(averageTimeMinutes)

      // Znalezienie najczęstszej przyczyny
      const reasonCounts = reasonsByClient[client].reduce((acc, reason) => {
        acc[reason] = (acc[reason] || 0) + 1;
        return acc;
      }, {});

      const mostCommonReason = Object.entries(reasonCounts).sort((a, b) => b[1] - a[1])[0]?.[0] || "Brak danych";

      return {
        client,
        totalIssues,
        averageTime: averageTimeFormatted,
        mostCommonReason,
      };
    });

    return summary;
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

  // Funkcja stosująca wszystkie filtry (klient + zakres dat)
  const applyFilters = useCallback(() => {
    let filtered = dashboardData;

    if (selectedClient) {
      filtered = filtered.filter((item) =>
        selectedClient === "Nieznany" ? !item.client : item.client === selectedClient
      );
    }

    if (selectedProject) {
      filtered = filtered.filter((item) => item.project === selectedProject);
    }

    if (startDate) {
      const start = startOfDay(new Date(startDate));
      filtered = filtered.filter((item) => new Date(item.created) >= start);
    }

    if (endDate) {
      const end = endOfDay(new Date(endDate));
      filtered = filtered.filter((item) => new Date(item.created) <= end);
    }

    setFilteredData(filtered);
  }, [dashboardData, selectedClient, selectedProject, startDate, endDate]);

  // Obsługa zmian w filtrach
  const handleClientFilter = (selected) => {
    setSelectedClient(selected);
  };

  const handleProjectFilter = (selected) => {
    setSelectedProject(selected);
  };

  const handleStartDateChange = (date) => {
    setStartDate(date);
  };

  const handleEndDateChange = (date) => {
    setEndDate(date);
  };

  // Wszelkie zmiany w filtrach automatycznie stosują filtry
  useEffect(() => {
    applyFilters();
  }, [applyFilters]);

  return (
    <div className="dashboard-container">
      <button
        className="top-left-nav-button"
        onClick={() => navigate("/")}
      >
        Strona główna
      </button>

      <h1 className="dashboard-heading">Dashboard zgłoszeń</h1>

      {/* Sekcja Podsumowania */}
      <div className="summary-section">
        <h2>Podsumowanie:</h2>
        {getDashboardSummary().length > 0 ? (
          <table className="summary-table">
            <thead>
              <tr>
                <th>Klient</th>
                <th>Ilość Zgłoszeń</th>
                <th>Średni Czas Spędzony</th>
                <th>Najczęstsza Przyczyna</th>
              </tr>
            </thead>
            <tbody>
              {getDashboardSummary().map((entry, index) => (
                <tr key={index}>
                  <td>{entry.client}</td>
                  <td>{entry.totalIssues}</td>
                  <td>{entry.averageTime}</td>
                  <td>{entry.mostCommonReason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="no-summary">Brak danych dla podsumowania.</div>
        )}
      </div>

      {/* Sekcja filtrów */}
      <div className="filters-container">
        <div className="filter-group">
          <label htmlFor="client-filter">Filtruj po kliencie:</label>
          <select
              id="client-filter"
              value={selectedClient}
              onChange={(e) => handleClientFilter(e.target.value)}
              className="filter-select"
          >
            <option value="">Wszystko</option>
            {getUniqueClients().map((client, index) => (
                <option key={index} value={client}>
                  {client}
                </option>
            ))}
          </select>
        </div>

        <div className="filter-group">
          <label htmlFor="project-filter">Filtruj po projekcie:</label>
          <select
              id="project-filter"
              value={selectedProject}
              onChange={(e) => handleProjectFilter(e.target.value)}
              className="filter-select"
          >
            <option value="">Wszystko</option>
            {getUniqueProjects().map((project, index) => (
                <option key={index} value={project}>
                  {project}
                </option>
            ))}
          </select>
        </div>

        <div className="filter-group">
          <label htmlFor="start-date">Data początkowa:</label>
          <input
              type="date"
              id="start-date"
              value={startDate}
              onChange={(e) => handleStartDateChange(e.target.value)}
              className="filter-date"
          />
        </div>

        <div className="filter-group">
          <label htmlFor="end-date">Data końcowa:</label>
          <input
              type="date"
              id="end-date"
              value={endDate}
              onChange={(e) => handleEndDateChange(e.target.value)}
              className="filter-date"
          />
        </div>
      </div>

      {/* Tabela zgłoszeń */}
      {loading ? (
          <div>Ładowanie danych...</div>
      ) : error ? (
          <div className="dashboard-error">Błąd: {error}</div>
      ) : (
          <table className="dashboard-table">
            <thead>
            <tr>
              <th>Klucz Zgłoszenia</th>
              <th>Klient</th>
              <th>Tytuł</th>
              <th>Przyczyna</th>
              <th>Data Zgłoszenia</th>
              <th>Czas Spędzony</th>
            </tr>
            </thead>
            <tbody>
            {filteredData.map((item) => (
              <tr key={item.key}>
                <td>{item.key}</td>
                <td>{item.client || "Nieznany"}</td>
                <td>{item.title}</td>
                <td>{item.reason || "Brak przyczyny"}</td>
                <td>
                  {new Date(item.created).toLocaleString("pl-PL", {
                    timeZone: "Europe/Warsaw",
                  })}
                </td>
                <td>{item.full_time || "Brak danych"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default Dashboard;