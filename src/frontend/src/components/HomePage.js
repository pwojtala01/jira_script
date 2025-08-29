import React from 'react';
import { useNavigate } from 'react-router-dom';
import './HomePage.css';

function HomePage() {
  const navigate = useNavigate();

  return (
    <div className="homepage-container">
      <h1>Panel</h1>

        <div className="homepage-buttons">
            <button
                className="homepage-button"
                onClick={() => navigate('/status-analyses')}
            >
                Analiza statusów
            </button>

            <button
                className="homepage-button"
                onClick={() => navigate('/custom-field-analyses')}
            >
                Analiza pola
            </button>

            <button
                className="homepage-button"
                onClick={() => navigate('/dashboard')}
            >
                Dashboard
            </button>

            <button
                className="homepage-button"
                onClick={() => navigate('/issues-version-list')}
            >
                Wersje
            </button>

            <button
                className="homepage-button"
                onClick={() => navigate('/quarterly')}
            >
                Executive board
            </button>
        </div>
    </div>
  );
}

export default HomePage;
