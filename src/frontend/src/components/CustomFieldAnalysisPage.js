import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import CustomFieldAnalyzer from "./CustomFieldAnalyzer";
import CustomFieldAnalysisList from "./CustomFieldAnalysisList";
import "./CustomFieldAnalysisPage.css";

function CustomFieldAnalysisPage() {
  const [activeTab, setActiveTab] = useState("new");
  const navigate = useNavigate();

  return (
      <div className="analysis-page-container">
          <button
              className="top-left-nav-button"
              onClick={() => navigate("/")}
          >
              Strona główna
          </button>

          <h2>Analiza pól zgłoszeń</h2>

          <div className="tab-buttons">
              <button
                  className={`tab-button ${activeTab === "new" ? "active" : ""}`}
                  onClick={() => setActiveTab("new")}
              >
                  Nowa analiza pola
              </button>
              <button
                  className={`tab-button ${activeTab === "list" ? "active" : ""}`}
                  onClick={() => setActiveTab("list")}
              >
                  Lista analiz
              </button>
          </div>

          <div className="tab-content">
              {activeTab === "new" ? (
                  <CustomFieldAnalyzer/>
              ) : (
                  <CustomFieldAnalysisList/>
              )}
          </div>
      </div>
  );
}

export default CustomFieldAnalysisPage;
