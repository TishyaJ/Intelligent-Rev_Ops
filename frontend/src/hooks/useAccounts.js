import { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { api } from '../api';

export function useAccounts() {
  const [accounts, setAccounts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedAccountId, setSelectedAccountId] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [signalFilter, setSignalFilter] = useState('all');

  const selectedAccountIdRef = useRef(selectedAccountId);
  useEffect(() => { selectedAccountIdRef.current = selectedAccountId; });

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getAccounts();
      if (data.accounts && Array.isArray(data.accounts)) {
        setAccounts(data.accounts);
        // Auto-select only if nothing is selected yet
        if (data.accounts.length > 0 && !selectedAccountIdRef.current) {
          setSelectedAccountId(data.accounts[0].id);
        }
      }
    } catch (err) {
      setError(err.message);
      setAccounts([]);
    } finally {
      setLoading(false);
    }
  }, []); // stable — never recreated

  useEffect(() => {
    loadAccounts();
  }, [loadAccounts]); // fires exactly once on mount

  const filteredAccounts = useMemo(() => {
    return accounts.filter((acc) => {
      const matchesSearch =
        acc.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        acc.tier.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesSignal = signalFilter === 'all' || acc.signal === signalFilter;
      return matchesSearch && matchesSignal;
    });
  }, [accounts, searchQuery, signalFilter]);

  const selectedAccount = useMemo(() => {
    return accounts.find((a) => a.id === selectedAccountId) || accounts[0] || null;
  }, [accounts, selectedAccountId]);

  return {
    accounts,
    filteredAccounts,
    selectedAccount,
    selectedAccountId,
    setSelectedAccountId,
    loading,
    error,
    searchQuery,
    setSearchQuery,
    signalFilter,
    setSignalFilter,
    reloadAccounts: loadAccounts,
  };
}
