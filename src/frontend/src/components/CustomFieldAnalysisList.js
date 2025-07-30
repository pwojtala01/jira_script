import React, { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer
} from "recharts";
import "./CustomFieldAnalysisList.css";
import {Link} from "react-router-dom";

function CustomFieldAnalysisList() {
  const [analyses, setAnalyses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [expandedId, setExpandedId] = useState(null);

    useEffect(() => {
    let intervalId;

    const fetchAnalyses = () => {
      fetch("http://127.0.0.1:8000/custom-field-analyses")
        .then((res) => {
          if (!res.ok) throw new Error("Błąd podczas pobierania danych");
          return res.json();
        })
        .then((data) => {
          setAnalyses(data);
          setLoading(false);
        })
        .catch((err) => {
          setError(err.message);
          setLoading(false);
          clearInterval(intervalId); // jeśli błąd, przerywamy polling
        });
    };

    fetchAnalyses();
    intervalId = setInterval(fetchAnalyses, 2000); // polling co 2 sekundy

    return () => clearInterval(intervalId); // posprzątaj po wyjściu ze strony
    },[]);


  const toggleExpand = (id) => {
    setExpandedId(expandedId === id ? null : id);
  };

  if (loading) return <p>Ładowanie analiz...</p>;
  if (error) return <p className="analysislist-error">Błąd: {error}</p>;
  if (analyses.length === 0) return <p>Brak dostępnych analiz.</p>;

  return (
    <div className="analysislist-container">
      <h2>Lista analiz customowych pól</h2>
      <Link to="/" className="fieldanalysis-back-link">← Powrót</Link>
      <ul className="analysislist-ul">
        {analyses.map(({ id, field_name, created_at, result, issue_keys }) => {
          const chartData = Object.entries(result).map(([key, value]) => ({
            category: key,
            count: value
          }));

          return (
            <li key={id} className="analysislist-li">
              <div
                className="analysislist-header"
                onClick={() => toggleExpand(id)}
              >
                <div>
                  <strong>{field_name}</strong> —{" "}
                  {new Date(created_at + "Z").toLocaleString("pl-PL", {
                    timeZone: "Europe/Warsaw"
                  })}
                </div>
                <button className="analysislist-button">
                  {expandedId === id ? "Zwiń" : "Rozwiń"}
                </button>
              </div>

              {expandedId === id && (
                <>
                  <p>
                    <strong>Analizowane zgłoszenia:</strong>{" "}
                    {issue_keys.join(", ")}
                  </p>

                  <div className="analysislist-chart">
                    <ResponsiveContainer>
                      <BarChart
                        data={chartData}
                        margin={{ top: 20, right: 30, left: 20, bottom: 5 }}
                      >
                        <XAxis dataKey="category" />
                        <YAxis allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#8884d8" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default CustomFieldAnalysisList;
