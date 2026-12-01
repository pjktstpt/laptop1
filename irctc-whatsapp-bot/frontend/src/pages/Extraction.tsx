import React, { useState, useMemo } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';
import { Cpu, CheckCircle, AlertCircle } from 'lucide-react';
import StatsCard from '../components/StatsCard';
import StatusBadge from '../components/StatusBadge';
import DataTable, { Column } from '../components/DataTable';
import { useExtractionResults } from '../hooks/useApi';

const MOCK_RECORDS = [
  { id: 1, document_id: 1, page_number: 1, extraction_method: 'pymupdf', tables_found: 0, status: 'completed', confidence_score: 0.99, duration_seconds: 0.12 },
  { id: 2, document_id: 1, page_number: 2, extraction_method: 'camelot_lattice', tables_found: 1, status: 'completed', confidence_score: 0.95, duration_seconds: 0.48 },
  { id: 3, document_id: 2, page_number: 1, extraction_method: 'pdfplumber', tables_found: 2, status: 'completed', confidence_score: 0.91, duration_seconds: 0.35 },
];

export default function Extraction() {
  const [statusFilter, setStatusFilter] = useState('');
  const { data, isLoading } = useExtractionResults({ status: statusFilter || undefined });

  const records = useMemo(() => {
    const raw = (data as any)?.recent || data?.items || MOCK_RECORDS;
    return raw.filter((r: any) => !statusFilter || r.status === statusFilter);
  }, [data, statusFilter]);

  const total = (data as any)?.total ?? records.length;
  const completed = (data as any)?.completed ?? records.filter((r: any) => r.status === 'completed' || r.status === 'success').length;
  const successRate = (data as any)?.success_rate ?? (total ? Math.round((completed / total) * 100) : 100);

  const methodChartData = useMemo(() => {
    const counts: Record<string, number> = {};
    records.forEach((r: any) => {
      const m = r.extraction_method || 'unknown';
      counts[m] = (counts[m] || 0) + 1;
    });
    return Object.entries(counts).map(([method, count]) => ({ method, count }));
  }, [records]);

  const columns: Column<any>[] = [
    { key: 'document_id', header: 'Document ID', render: (r) => String(r.document_id).slice(0, 8) },
    { key: 'page_number', header: 'Page', sortable: true },
    { key: 'extraction_method', header: 'Method', sortable: true, className: 'font-mono text-xs' },
    { key: 'tables_found', header: 'Tables', render: (r) => r.tables_found ?? r.table_count ?? 0 },
    { key: 'status', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'confidence_score',
      header: 'Confidence',
      render: (r) => (r.confidence_score != null ? `${Math.round(r.confidence_score * 100)}%` : '—'),
    },
    {
      key: 'duration_seconds',
      header: 'Duration',
      render: (r) => (r.duration_seconds != null ? `${r.duration_seconds}s` : '—'),
    },
    {
      key: 'error_message',
      header: 'Error',
      render: (r) => <span className="text-xs text-red-600">{r.error_message || '—'}</span>,
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Extraction Monitoring</h1>
        <p className="text-sm text-gray-500 mt-1">Hybrid PDF extraction pipeline metrics and table validation logs</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatsCard title="Total Extractions" value={total} icon={Cpu} color="blue" />
        <StatsCard title="Success Rate" value={`${successRate}%`} icon={CheckCircle} color="green" />
        <StatsCard title="Failed Pages" value={total - completed} icon={AlertCircle} color={total - completed > 0 ? 'red' : 'gray'} />
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-6 shadow-sm">
        <h2 className="text-base font-semibold text-gray-900 mb-4">Extraction Methods Used</h2>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={methodChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis dataKey="method" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="flex justify-end">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="">All Statuses</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <DataTable columns={columns} data={records} keyExtractor={(r) => r.id} loading={isLoading} />
    </div>
  );
}
