import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './styles/tokens.css';
import './styles/base.css';
import './styles.css';
import './styles/shell.css';
import './styles/controls.css';
import './styles/scanner.css';
import './styles/sheet.css';
import './styles/report.css';
import './styles/history.css';

createRoot(document.getElementById('root')).render(<React.StrictMode><App /></React.StrictMode>);
