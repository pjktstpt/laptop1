import React, { useState, useMemo } from 'react';
import { RefreshCw } from 'lucide-react';
import DataTable, { Column } from '../components/DataTable';
import StatusBadge from '../components/StatusBadge';
import { useDocuments, useReprocessPackage } from '../hooks/useApi';
import { PackageDocument } from '../services/api';

const MOCK_DOCS: (PackageDocument & { package_code?: string })[] = [
  {
    id: 1,
    package_id: 1,
    package_code: 'TEST-GOA-001',
    filename: 'TEST-GOA-001_v001.pdf',
    original_url: 'https://www.irctctourism.com/pdfs/TEST-GOA-001.pdf',
    file_hash: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    version: 1,
    download_date: new Date().toISOString(),
    extraction_status: 'success',
    validation_status: 'valid',
    extraction_record_count: 3,
  },
  {
    id: 2,
    package_id: 2,
    package_code: 'TEST-KASHI-001',
    filename: 'TEST-KASHI-001_v001.pdf',
    original_url: 'https://www.irctctourism.com/pdfs/TEST-KASHI-001.pdf',
    file_hash: '8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4',
    version: 1,
    download_date: new Date().toISOString(),
    extraction_status: 'success',
    validation_status: 'valid',
    extraction_record_count: 2,
  },
];

export default function Documents() {
  const [statusFilter, setStatusFilter] = useState('');
  const [pkgFilter, setPkgFilter] = useState('');
  const { data, isLoading } = useDocuments({
    extraction_status: statusFilter || undefined,
    package_code: pkgFilter || undefined,
  });
  const reprocess = useReprocessPackage();

  const docs = useMemo(() => {
    const raw = data?.items && data.items.length > 0 ? data.items : MOCK_DOCS;
    return raw.filter((d: any) => {
      const okStatus = !statusFilter || d.extraction_status === statusFilter;
      const okPkg = !pkgFilter || (d.package_code || d.filename || '').toLowerCase().includes(pkgFilter.toLowerCase());
      return okStatus && okPkg;
    });
  }, [data, statusFilter, pkgFilter]);

  const columns: Column<any>[] = [
    { key: 'filename', header: 'Filename', sortable: true, className: 'font-mono text-xs font-medium' },
    { key: 'package_code', header: 'Package Code', render: (r) => r.package_code || r.package_id || '—' },
    { key: 'version', header: 'Version', render: (r) => `v${r.version ?? r.version_number ?? 1}` },
    {
      key: 'download_date',
      header: 'Download Date',
      render: (r) => (r.download_date ? new Date(r.download_date).toLocaleDateString() : '—'),
    },
    {
      key: 'file_hash',
      header: 'SHA-256 Hash',
      render: (r) => (
        <span className="font-mono text-xs text-gray-500">
          {(r.file_hash || r.sha256_hash || '').slice(0, 12) || '—'}...
        </span>
      ),
    },
    {
      key: 'extraction_status',
      header: 'Extraction',
      render: (r) => <StatusBadge status={r.extraction_status || 'pending'} />,
    },
    {
      key: 'validation_status',
      header: 'Validation',
      render: (r) => <StatusBadge status={r.validation_status || 'pending'} />,
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (r) => (
        <button
          onClick={(e) => {
            e.stopPropagation();
            if (typeof r.package_id === 'number') reprocess.mutate(r.package_id);
          }}
          className="inline-flex items-center gap-1 text-xs text-blue-600 hover:text-blue-800 font-medium"
        >
          <RefreshCw size={12} /> Reprocess
        </button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Document Management</h1>
        <p className="text-sm text-gray-500 mt-1">Downloaded package PDFs, version history, and extraction status</p>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col sm:flex-row gap-3">
        <input
          type="text"
          value={pkgFilter}
          onChange={(e) => setPkgFilter(e.target.value)}
          placeholder="Filter by package code or filename..."
          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="">All Extraction Statuses</option>
          <option value="success">Success</option>
          <option value="completed">Completed</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
          <option value="quarantined">Quarantined</option>
        </select>
      </div>

      <DataTable columns={columns} data={docs} keyExtractor={(r) => r.id} loading={isLoading} />
    </div>
  );
}
