// App.js
import React from 'react';
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import HomePage from './components/HomePage';
import JobList from './components/JobList';
import JobDetails from './components/JobDetails';
import CustomFieldAnalysisPage from "./components/CustomFieldAnalysisPage";

function App() {
  return (
    <Router>
      <Routes>
          <Route path="/" element={<HomePage />} />
        <Route path="/status-analyses" element={<JobList />} />
        <Route path="/job/:jobId" element={<JobDetails />} />
          <Route path="/custom-field-analyses" element={<CustomFieldAnalysisPage />} />
      </Routes>
    </Router>
  );
}

export default App;
