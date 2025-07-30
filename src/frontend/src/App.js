// App.js
import React from 'react';
import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import JobList from './components/JobList';
import JobDetails from './components/JobDetails';
import CustomFieldAnalysisList from "./components/CustomFieldAnalysisList";

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<JobList />} />
        <Route path="/job/:jobId" element={<JobDetails />} />
          <Route path="/custom-field-analyses" element={<CustomFieldAnalysisList />} />
      </Routes>
    </Router>
  );
}

export default App;
