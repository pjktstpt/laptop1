import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, ExternalLink } from 'lucide-react';
import DataTable, { Column } from '../components/DataTable';
import StatusBadge from '../components/StatusBadge';
import { usePackages } from '../hooks/useApi';
import { TourPackage } from '../services/api';

const MOCK_PACKAGES: TourPackage[] = [
  {
    id: 1,
    package_code: 'TEST-GOA-001',
    name: 'TEST DATA - Goa Beach Paradise Tour',
    category: 'domestic',
    destination: 'Goa',
    duration_days: 6,
    duration_nights: 5,
    status: 'active',
    source_url: 'https://www.irctctourism.com/package/TEST-GOA-001',
    last_synced_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    document_count: 1,
  },
  {
    id: 2,
    package_code: 'TEST-KASHI-001',
    name: 'TEST DATA - Kashi Yatra Pilgrimage',
    category: 'pilgrimage',
    destination: 'Varanasi',
    duration_days: 4,
    duration_nights: 3,
    status: 'active',
    source_url: 'https://www.irctctourism.com/package/TEST-KASHI-001',
    last_synced_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    document_count: 1,
  },
  {
    id: 3,
    package_code: 'TEST-KERALA-001',
    name: 'TEST DATA - Kerala Backwaters Tour',
    category: 'domestic',
    destination: 'Kerala',
    duration_days: 6,
    duration_nights: 5,
    status: 'active',
    source_url: 'https://www.irctctourism.com/package/TEST-KERALA-001',
    last_synced_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    document_count: 0,
  },
  {
    id: 4,
    package_code: 'TEST-SHIMLA-001',
    name: 'TEST DATA - Shimla Manali Hill Tour',
    category: 'domestic',
    destination: 'Shimla',
    duration_days: 7,
    duration_nights: 6,
    status: 'active',
    source_url: 'https://www.irctctourism.com/package/TEST-SHIMLA-001',
    last_synced_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    document_count: 0,
  },
  {
    id: 5,
    package_code: 'TEST-RAJASTHAN-001',
    name: 'TEST DATA - Royal Rajasthan Heritage Tour',
    category: 'domestic',
    destination: 'Rajasthan',
    duration_days: 8,
    duration_nights: 7,
    status: 'active',
    source_url: 'https://www.irctctourism.com/package/TEST-RAJASTHAN-001',
    last_synced_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    document_count: 0,
  },
];

export default function Packages() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('all');

  const { data, isLoading } = usePackages({
    q: search || undefined,
    category: category || undefined,
    status: status === 'all' ? undefined : status,
  });

  const packages = useMemo(() => {
    const raw = data?.items && data.items.length > 0 ? data.items : MOCK_PACKAGES;
    return raw.filter((p) => {
      const matchesSearch =
        !search ||
        p.name.toLowerCase().includes(search.toLowerCase()) ||
        p.package_code.toLowerCase().includes(search.toLowerCase()) ||
        (p.destination || '').toLowerCase().includes(search.toLowerCase());
      const matchesCat = !category || p.category === category;
      const matchesStatus = status === 'all' || p.status === status;
      return matchesSearch && matchesCat && matchesStatus;
    });
  }, [data, search, category, status]);

  const columns: Column<TourPackage>[] = [
    { key: 'package_code', header: 'Code', sortable: true, className: 'font-mono text-xs font-semibold' },
    { key: 'name', header: 'Package Name', sortable: true },
    { key: 'category', header: 'Category', sortable: true },
    { key: 'destination', header: 'Destination', sortable: true },
    {
      key: 'status',
      header: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'last_synced_at',
      header: 'Last Synced',
      render: (row) => (row.last_synced_at ? new Date(row.last_synced_at).toLocaleDateString() : '—'),
    },
    {
      key: 'source_url',
      header: 'Source',
      render: (row) => (
        <a
          href={row.source_url}
          target="_blank"
          rel="noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="text-blue-600 hover:underline inline-flex items-center gap-1"
        >
          Link <ExternalLink size={12} />
        </a>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Tour Packages</h1>
        <p className="text-sm text-gray-500 mt-1">Discovered IRCTC Tourism packages and knowledge base records</p>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-gray-200 p-4 flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, code, or destination..."
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="">All Categories</option>
          <option value="domestic">Domestic</option>
          <option value="international">International</option>
          <option value="pilgrimage">Pilgrimage</option>
          <option value="rail">Rail</option>
          <option value="air">Air</option>
          <option value="bharat-gaurav">Bharat Gaurav</option>
        </select>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          <option value="withdrawn">Withdrawn</option>
        </select>
      </div>

      <DataTable
        columns={columns}
        data={packages}
        keyExtractor={(row) => row.id ?? row.package_code}
        onRowClick={(row) => navigate(`/packages/${row.package_code || row.id}`)}
        loading={isLoading}
        pageSize={20}
      />
    </div>
  );
}
