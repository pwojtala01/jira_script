// App.js
import React from 'react';
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import HomePage from './components/HomePage';
import JobList from './components/JobList';
import JobDetails from './components/JobDetails';
import CustomFieldAnalysisPage from "./components/CustomFieldAnalysisPage";
import Dashboard from "./components/Dashboard";
import IssueVersionList from "./components/IssueVersionList";
import QuarterlyReport from "./components/QuarterlyReport";

function App() {
  return (
    <Router>
      <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/status-analyses" element={<JobList />} />
          <Route path="/issue/:issueKey" element={<JobDetails />} />
          <Route path="/custom-field-analyses" element={<CustomFieldAnalysisPage />} />
          <Route path="/issues-version-list" element={<IssueVersionList />} />
          <Route path="/quarterly" element={<QuarterlyReport />} />
      </Routes>
    </Router>
  );
}

export default App;
