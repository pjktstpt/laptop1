import React from 'react';

interface StatusBadgeProps {
  status: string;
  variant?: 'success' | 'warning' | 'error' | 'info' | 'neutral';
}

const variantClasses: Record<string, string> = {
  success: 'bg-green-100 text-green-800 border border-green-200',
  warning: 'bg-yellow-100 text-yellow-800 border border-yellow-200',
  error: 'bg-red-100 text-red-800 border border-red-200',
  info: 'bg-blue-100 text-blue-800 border border-blue-200',
  neutral: 'bg-gray-100 text-gray-700 border border-gray-200',
};

function inferVariant(status: string): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  const s = status.toLowerCase().trim();
  if (['active', 'completed', 'verified', 'ok', 'healthy', 'success', 'valid', 'online'].includes(s))
    return 'success';
  if (['pending', 'processing', 'running', 'warning', 'partial'].includes(s)) return 'warning';
  if (['failed', 'error', 'quarantined', 'invalid', 'unavailable', 'withdrawn', 'offline'].includes(s))
    return 'error';
  if (['inactive', 'disabled', 'skipped'].includes(s)) return 'neutral';
  return 'info';
}

const StatusBadge: React.FC<StatusBadgeProps> = ({ status, variant }) => {
  const v = variant ?? inferVariant(status);
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${variantClasses[v]}`}
    >
      {status}
    </span>
  );
};

export default StatusBadge;
