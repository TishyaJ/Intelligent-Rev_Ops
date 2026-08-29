import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '../api';

export function useEvents() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(false);
  const initialFetch = useRef(true);

  const fetchEvents = useCallback(async () => {
    // Only show loading indicator on the very first fetch — not on background polls.
    const isFirst = initialFetch.current;
    if (isFirst) setLoading(true);
    try {
      const data = await api.getEvents(30);
      if (data.events && Array.isArray(data.events)) {
        setEvents(data.events);
      }
    } catch {
      // Background poll failure is non-fatal
    } finally {
      if (isFirst) {
        setLoading(false);
        initialFetch.current = false;
      }
    }
  }, []);

  useEffect(() => {
    fetchEvents();
    const interval = setInterval(fetchEvents, 10000); // refresh every 10s
    return () => clearInterval(interval);
  }, [fetchEvents]);

  return {
    events,
    loading,
    refreshEvents: fetchEvents,
  };
}
