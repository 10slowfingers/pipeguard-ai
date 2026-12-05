import { render, screen } from '@testing-library/react';
import { App } from './App';

describe('App shell', () => {
  it('renders PipeGuard wordmark and empty-state install hint', () => {
    render(<App />);
    expect(screen.getByText('PipeGuard')).toBeInTheDocument();
    expect(screen.getByText('pip install pipeguard-airflow')).toBeInTheDocument();
  });
});
