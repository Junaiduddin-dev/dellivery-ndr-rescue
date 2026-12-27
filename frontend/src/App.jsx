import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock3,
  Download,
  Filter,
  Headphones,
  LayoutDashboard,
  LogOut,
  MessageCircle,
  MoreHorizontal,
  Package,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Truck,
  UserRound,
  Users,
} from "lucide-react";

import "./App.css";
import { apiFetch, healthUrl } from "./api";

function StatCard({ title, value, change, icon: Icon, color, trend }) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <span>{title}</span>
        <div className={`stat-icon ${color}`}>
          <Icon size={19} />
        </div>
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-bottom">
        <span className={`stat-change ${trend}`}>
          {trend === "up" ? (
            <ArrowUpRight size={14} />
          ) : (
            <ArrowDownRight size={14} />
          )}
          {change}
        </span>
        <span className="stat-period">current data</span>
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const styles = {
    Open: "status-gray",
    "Awaiting resolution": "status-yellow",
    Closed: "status-green",
    "In conversation": "status-purple",
    Rescued: "status-green",
    "Awaiting reply": "status-yellow",
    "Human takeover": "status-blue",
    RTO: "status-red",
  };

  return (
    <span className={`status-badge ${styles[status] || "status-gray"}`}>
      <span className="status-dot" />
      {status}
    </span>
  );
}

function App() {
  const [shipments, setShipments] = useState([]);
  const [selectedShipment, setSelectedShipment] = useState(null);
  const [showShipmentDetails, setShowShipmentDetails] = useState(false);

  const [currentPage, setCurrentPage] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [nextPage, setNextPage] = useState(null);

  const pageSize = 50;

  const [activeNav, setActiveNav] = useState("Overview");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");

  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([]);

  const [showNotifications, setShowNotifications] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [isSending, setIsSending] = useState(false);
  const [conversationError, setConversationError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(false);
  const historyRequestRef = useRef(0);

  const [settings, setSettings] = useState({
    notifications: true,
    sound: false,
    compactView: false,
  });

  const [metrics, setMetrics] = useState(null);
  const [metricsError, setMetricsError] = useState("");



  // Load operational metrics from the backend database.
  useEffect(() => {
    let isMounted = true;

    async function loadMetrics() {
      try {
        setMetricsError("");

        const response = await apiFetch("/api/metrics");

        if (!response.ok) {
          throw new Error(`Metrics API returned HTTP ${response.status}`);
        }

        const data = await response.json();

        if (isMounted) {
          setMetrics(data);
        }
      } catch (error) {
        if (isMounted) {
          setMetricsError(
            error.message || "Unable to load operational metrics."
          );
        }
      }
    }

    loadMetrics();

    return () => {
      isMounted = false;
    };
  }, []);

  // Load live NDR shipments from the backend.
  useEffect(() => {
    let isMounted = true;

    async function loadShipments() {
      try {
        setIsLoading(true);
        setLoadError("");

        const response = await apiFetch(`/api/ndr?status=open&page=${currentPage}&per_page=${pageSize}`
        );

        if (!response.ok) {
          throw new Error(`Backend returned HTTP ${response.status}`);
        }

        const payload = await response.json();

        const records = Array.isArray(payload.events)
          ? payload.events
          : null;

        if (!records) {
          throw new Error(
            "The API response did not contain a shipment list."
          );
        }

        const liveShipments = records.map((record, index) => {
          const reasonLabels = {
            CUSTOMER_NOT_REACHABLE: "Customer not reachable",
            ADDRESS_ISSUE: "Address issue",
            FUTURE_DELIVERY_REQUESTED: "Future delivery requested",
            CUSTOMER_REFUSED: "Customer refused",
            COD_NOT_READY: "COD not ready",
          };

          const reasonCode = record.reason_code || "UNKNOWN";

          const status = record.status
            ? String(record.status)
                .replaceAll("_", " ")
                .toLowerCase()
                .replace(/\b\w/g, (letter) => letter.toUpperCase())
            : "Status unavailable";

          const codAmount =
            record.cod_amount !== null &&
            record.cod_amount !== undefined
              ? `₹${Number(record.cod_amount).toLocaleString("en-IN")}`
              : "Not provided";

          return {
            awb: record.awb || `Unknown shipment ${index + 1}`,
            customer: "Customer details unavailable",
            initials: "—",
            reason:
              reasonLabels[reasonCode] ||
              reasonCode.replaceAll("_", " "),
            language: record.language || "Not provided",
            paymentMode: record.payment_mode || "Not provided",
            attemptNo: record.attempt_no ?? "Not provided",
            status,
            time: record.attempted_at
              ? new Date(record.attempted_at).toLocaleString()
              : "Time unavailable",
            amount: codAmount,
            color: ["purple", "orange", "blue", "pink", "green"][
              index % 5
            ],
          };
        });

        if (isMounted) {
          setShipments(liveShipments);
          setTotalCount(Number(payload.total) || 0);
          setNextPage(payload.next_page ?? null);

          setSelectedShipment((current) => {
            if (!liveShipments.length) return null;

            return (
              liveShipments.find(
                (item) => item.awb === current?.awb
              ) || liveShipments[0]
            );
          });
        }
      } catch (error) {
        if (isMounted) {
          setLoadError(
            error.message || "Unable to load shipments."
          );

          setShipments([]);
          setTotalCount(0);
          setNextPage(null);
          setSelectedShipment(null);
        }
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    }

    loadShipments();

    return () => {
      isMounted = false;
    };
  }, [currentPage]);

  const filteredShipments = useMemo(() => {
    return shipments.filter((shipment) => {
      const matchesSearch = shipment.awb
        .toLowerCase()
        .includes(search.trim().toLowerCase());

      const matchesFilter =
        filter === "All" ||
        shipment.status.toLowerCase() === filter.toLowerCase();

      return matchesSearch && matchesFilter;
    });
  }, [shipments, search, filter]);

  const totalShipments = totalCount;

  const totalPages = Math.max(
    1,
    Math.ceil(totalCount / pageSize)
  );

  async function sendMessage() {
    const text = message.trim();

    if (!text || !selectedShipment || isSending) {
      return;
    }

    const awb = selectedShipment.awb;

    setIsSending(true);
    setConversationError("");

    try {
      const response = await apiFetch(`/api/conversations/${encodeURIComponent(awb)}/messages`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            message: text,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || `Request failed: HTTP ${response.status}`
        );
      }

      await loadConversationHistory(awb);
      setMessage("");
    } catch (error) {
      setConversationError(
        error.message || "Unable to contact the backend."
      );
    } finally {
      setIsSending(false);
    }
  }

  function takeOver() {
    if (!selectedShipment) return;

    setShipments((previous) =>
      previous.map((shipment) =>
        shipment.awb === selectedShipment.awb
          ? { ...shipment, status: "Human takeover" }
          : shipment
      )
    );

    setSelectedShipment((previous) => ({
      ...previous,
      status: "Human takeover",
    }));
  }

  function exportShipments() {
    const headers = [
      "AWB",
      "Customer details",
      "Reason",
      "Language",
      "Payment mode",
      "Attempt number",
      "Attempted at",
      "Status",
      "COD amount",
    ];

    const rows = shipments.map((shipment) => [
      shipment.awb,
      shipment.customer,
      shipment.reason,
      shipment.language,
      shipment.paymentMode,
      shipment.attemptNo,
      shipment.time,
      shipment.status,
      shipment.amount,
    ]);

    const csv = [headers, ...rows]
      .map((row) =>
        row
          .map(
            (value) =>
              `"${String(value).replaceAll('"', '""')}"`
          )
          .join(",")
      )
      .join("\n");

    const blob = new Blob([csv], {
      type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "dellivery-ndr-shipments.csv";
    link.click();

    URL.revokeObjectURL(url);
  }

  async function loadConversationHistory(awb) {
    const requestId = ++historyRequestRef.current;

    try {
      setHistoryLoading(true);
      setConversationError("");
      const response = await apiFetch(`/api/conversations/${encodeURIComponent(awb)}/history`
      );

      if (!response.ok) {
        throw new Error(`History API returned HTTP ${response.status}`);
      }

      const data = await response.json();
      const history = Array.isArray(data.messages) ? data.messages : [];

      if (requestId !== historyRequestRef.current) return;

      setMessages(
        history.map((item) => ({
          sender: item.sender,
          text: item.message,
          time: item.created_at
            ? new Date(item.created_at).toLocaleString()
            : "Time unavailable",
          action: item.action,
          conversationStatus: item.conversation_status,
          currentStep: item.current_step,
        }))
      );
    } catch (error) {
      if (requestId !== historyRequestRef.current) return;
      setMessages([]);
      setConversationError(
        error.message || "Unable to load conversation history."
      );
    } finally {
      if (requestId === historyRequestRef.current) {
        setHistoryLoading(false);
      }
    }
  }

  useEffect(() => {
    if (selectedShipment?.awb) {
      loadConversationHistory(selectedShipment.awb);
    } else {
      // Invalidate any in-flight history request when no shipment is selected.
      // The conversation panel is hidden in this state, and selectShipment()
      // clears messages before opening another conversation.
      historyRequestRef.current += 1;
    }
  }, [selectedShipment?.awb]);

  function selectShipment(shipment) {
    setSelectedShipment(shipment);
    setMessages([]);
    setConversationError("");
    setMessage("");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Truck size={23} />
          </div>

          <div>
            <div className="brand-name">dellivery</div>
            <div className="brand-subtitle">NDR RESCUE</div>
          </div>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-avatar">D</div>

          <div className="workspace-info">
            <strong>Operations team</strong>
            <span>India workspace</span>
          </div>

          <ChevronDown size={15} />
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav className="navigation">
          {[
            { name: "Overview", icon: LayoutDashboard },
            { name: "Shipments", icon: Package },
            { name: "Conversations", icon: MessageCircle },
            { name: "Customers", icon: Users },
            { name: "Analytics", icon: Activity },
            { name: "Settings", icon: Settings },
          ].map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={`nav-item ${
                activeNav === name ? "active" : ""
              }`}
              onClick={() => {
                setActiveNav(name);
                setShowNotifications(false);
              }}
            >
              <Icon size={18} />
              <span>{name}</span>

              {name === "Shipments" && (
                <span className="nav-count">
                  {totalCount.toLocaleString("en-IN")}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <form method="post" action="/auth/logout">
            <button type="submit" className="nav-item">
              <LogOut size={18} />
              <span>Sign out</span>
            </button>
          </form>

          <div className="support-card">
            <div className="support-icon">
              <Headphones size={19} />
            </div>

            <strong>Need assistance?</strong>
            <p>Our support team is here to help.</p>

            <button onClick={() => setActiveNav("Support")}>
              Contact support <ChevronRight size={14} />
            </button>
          </div>

          <div className="profile">
            <div className="profile-avatar">JD</div>

            <div className="profile-info">
              <strong>Operations Admin</strong>
              <span>Administrator</span>
            </div>

            <MoreHorizontal size={19} />
          </div>
        </div>
      </aside>
            <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{activeNav}</strong>
          </div>

          <div className="topbar-actions">
            <div className="system-status">
              <span className="live-dot" />
              System operational
            </div>

            <button
              className="icon-button notification-button"
              onClick={() =>
                setShowNotifications(!showNotifications)
              }
              aria-label="Notifications"
            >
              <Bell size={19} />

              {settings.notifications && (
                <span className="notification-dot" />
              )}
            </button>

            {showNotifications && (
              <div className="notification-popover">
                <strong>Notifications</strong>
                <p>
                  You have 8 conversations awaiting customer replies.
                </p>
                <p>All systems are operational.</p>
              </div>
            )}
          </div>
        </header>

        <div className="dashboard-content">

          {/* SHIPMENTS PAGE */}
          {activeNav === "Shipments" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">WORKSPACE</div>
                  <h1>Shipments</h1>
                  <p>Track and manage failed delivery attempts.</p>
                </div>

                <button
                  className="secondary-button"
                  onClick={exportShipments}
                >
                  <Download size={16} />
                  Export report
                </button>
              </section>

              <section className="demo-notice">
                <AlertCircle size={17} />
                <span>
                  Live shipment data from the TMS API.
                  Customer contact details are not provided.
                </span>
              </section>

              {showShipmentDetails && selectedShipment && (
                <section className="panel shipment-detail-panel">
                  <div className="shipment-detail-header">
                    <div>
                      <div className="eyebrow">SHIPMENT OVERVIEW</div>
                      <h2>Shipment details</h2>
                      <p>Tracking reference: {selectedShipment.awb}</p>
                    </div>
                    <div className="shipment-detail-header-actions">
                      <StatusBadge status={selectedShipment.status} />
                      <button
                        type="button"
                        className="secondary-button compact"
                        onClick={() => setShowShipmentDetails(false)}
                      >
                        Close
                      </button>
                    </div>
                  </div>

                  <div className="shipment-detail-grid">
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">NDR reason</span>
                      <strong>{selectedShipment.reason}</strong>
                    </div>
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">COD amount</span>
                      <strong>{selectedShipment.amount}</strong>
                    </div>
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">Payment mode</span>
                      <strong>{selectedShipment.paymentMode}</strong>
                    </div>
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">Delivery attempt</span>
                      <strong>{selectedShipment.attemptNo}</strong>
                    </div>
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">Customer language</span>
                      <strong>{selectedShipment.language}</strong>
                    </div>
                    <div className="shipment-detail-card">
                      <span className="shipment-detail-label">Customer information</span>
                      <strong>Not provided by TMS endpoint</strong>
                    </div>
                  </div>

                  <div className="shipment-history">
                    <div className="shipment-history-title">
                      <Clock3 size={17} />
                      <div>
                        <strong>Latest delivery attempt</strong>
                        <span>Available event information from the TMS response</span>
                      </div>
                    </div>
                    <div className="shipment-history-event">
                      <span className="shipment-history-marker" />
                      <div>
                        <strong>Delivery attempt recorded</strong>
                        <p>{selectedShipment.reason}</p>
                        <span>{selectedShipment.time}</span>
                      </div>
                    </div>
                    <p className="shipment-history-note">
                      The current NDR endpoint provides the latest attempt details, not a complete courier scan history.
                    </p>
                  </div>

                  <div className="shipment-detail-footer">
                    <span className="demo-caption">Customer contact details and full tracking history are not available from this endpoint.</span>
                    <button
                      type="button"
                      className="takeover-button"
                      onClick={() => {
                        selectShipment(selectedShipment);
                        setActiveNav("Conversations");
                        setShowShipmentDetails(false);
                      }}
                    >
                      <MessageCircle size={16} />
                      Open conversation
                    </button>
                  </div>
                </section>
              )}

              <section className="panel shipments-panel">
                <div className="panel-heading shipments-heading">
                  <div>
                    <h2>NDR shipments</h2>
                    <p>
                      {totalCount.toLocaleString("en-IN")} open
                      NDR shipments
                    </p>
                  </div>

                  <button
                    className="secondary-button compact"
                    onClick={exportShipments}
                  >
                    <Download size={15} />
                    Export
                  </button>
                </div>

                <div className="table-toolbar">
                  <div className="search-box">
                    <Search size={16} />

                    <input
                      placeholder="Search by AWB..."
                      value={search}
                      onChange={(event) =>
                        setSearch(event.target.value)
                      }
                    />
                  </div>

                  <div className="filter-control">
                    <Filter size={15} />

                    <select
                      value={filter}
                      onChange={(event) =>
                        setFilter(event.target.value)
                      }
                    >
                      <option value="All">All shipments</option>
                      <option value="Open">Open</option>
                      <option value="Human takeover">
                        Human takeover
                      </option>
                      <option value="Status unavailable">
                        Status unavailable
                      </option>
                    </select>
                  </div>
                </div>

                <div className="table-scroll">
                  <table className="shipment-table">
                    <thead>
                      <tr>
                        <th>SHIPMENT / CUSTOMER</th>
                        <th>NDR REASON</th>
                        <th>LANGUAGE</th>
                        <th>PAYMENT</th>
                        <th>ATTEMPT</th>
                        <th>STATUS</th>
                        <th>COD AMOUNT</th>
                        <th />
                      </tr>
                    </thead>

                    <tbody>
                      {isLoading && (
                        <tr>
                          <td colSpan="8" className="empty-state">
                            Loading shipments...
                          </td>
                        </tr>
                      )}

                      {!isLoading && loadError && (
                        <tr>
                          <td colSpan="8" className="empty-state">
                            {loadError}
                          </td>
                        </tr>
                      )}

                      {!isLoading &&
                        !loadError &&
                        filteredShipments.map((shipment) => (
                          <tr
                            key={shipment.awb}
                            className={
                              selectedShipment?.awb === shipment.awb
                                ? "selected-row"
                                : ""
                            }
                            onClick={() => {
                              setSelectedShipment(shipment);
                              setShowShipmentDetails(true);
                            }}
                          >
                            <td>
                              <div className="customer-cell">
                                <div
                                  className={`customer-avatar ${shipment.color}`}
                                >
                                  {shipment.initials}
                                </div>

                                <div>
                                  <strong>
                                    {shipment.customer}
                                  </strong>
                                  <span>{shipment.awb}</span>
                                </div>
                              </div>
                            </td>

                            <td>{shipment.reason}</td>
                            <td>{shipment.language}</td>
                            <td>{shipment.paymentMode}</td>
                            <td>{shipment.attemptNo}</td>

                            <td>
                              <StatusBadge status={shipment.status} />
                            </td>

                            <td className="amount-cell">
                              {shipment.amount}
                            </td>

                            <td>
                              <button
                                type="button"
                                className="row-action"
                                aria-label={`View details for ${shipment.awb}`}
                                onClick={(event) => {
                                  event.preventDefault();
                                  event.stopPropagation();
                                  setSelectedShipment(shipment);
                                  setShowShipmentDetails(true);
                                }}
                              >
                                <ChevronRight size={17} />
                              </button>
                            </td>
                          </tr>
                        ))}

                      {!isLoading &&
                        !loadError &&
                        filteredShipments.length === 0 && (
                          <tr>
                            <td colSpan="8" className="empty-state">
                              No shipments found.
                            </td>
                          </tr>
                        )}
                    </tbody>
                  </table>
                </div>

                <div className="table-footer">
                  <span>
                    Page {currentPage} of {totalPages}
                  </span>

                  <div className="pagination-controls">
                    <button
                      className="secondary-button compact"
                      disabled={currentPage <= 1 || isLoading}
                      onClick={() => {
                        setCurrentPage((page) =>
                          Math.max(1, page - 1)
                        );
                        setSelectedShipment(null);
                        setMessages([]);
                      }}
                    >
                      Previous
                    </button>

                    <button
                      className="secondary-button compact"
                      disabled={!nextPage || isLoading}
                      onClick={() => {
                        if (nextPage) {
                          setCurrentPage(nextPage);
                          setSelectedShipment(null);
                          setMessages([]);
                        }
                      }}
                    >
                      Next
                    </button>
                  </div>
                </div>
              </section>

            </>
          )}

          {/* CONVERSATIONS PAGE */}
          {activeNav === "Conversations" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">WORKSPACE</div>
                  <h1>Conversations</h1>
                  <p>Review customer messages and test the NDR rescue agent.</p>
                </div>
                <button
                  className="secondary-button"
                  onClick={() => setActiveNav("Shipments")}
                >
                  <Package size={16} /> Browse shipments
                </button>
              </section>

              <section className="conversation-workspace">
                <aside className="panel conversation-inbox">
                  <div className="conversation-inbox-heading">
                    <div>
                      <h2>NDR inbox</h2>
                      <p>{filteredShipments.length} shipments on this page</p>
                    </div>
                    <MessageCircle size={19} />
                  </div>
                  <div className="conversation-inbox-list">
                    {isLoading && <div className="empty-state">Loading shipments...</div>}
                    {!isLoading && loadError && (
                      <div className="empty-state">{loadError}</div>
                    )}
                    {!isLoading && !loadError && filteredShipments.map((shipment) => (
                      <button
                        type="button"
                        key={shipment.awb}
                        className={`conversation-inbox-item ${selectedShipment?.awb === shipment.awb ? "active" : ""}`}
                        onClick={() => selectShipment(shipment)}
                      >
                        <span className={`customer-avatar ${shipment.color}`}>{shipment.initials}</span>
                        <span className="conversation-inbox-copy">
                          <strong>{shipment.awb}</strong>
                          <small>{shipment.reason}</small>
                          <small>{shipment.language} · {shipment.paymentMode}</small>
                        </span>
                        <ChevronRight size={16} />
                      </button>
                    ))}
                    {!isLoading && !loadError && filteredShipments.length === 0 && (
                      <div className="empty-state">No shipments found.</div>
                    )}
                  </div>
                  <div className="conversation-inbox-footer">
                    <span>Page {currentPage} of {totalPages}</span>
                    <div className="pagination-controls">
                      <button
                        type="button"
                        className="secondary-button compact"
                        disabled={currentPage <= 1 || isLoading}
                        onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                      >Previous</button>
                      <button
                        type="button"
                        className="secondary-button compact"
                        disabled={!nextPage || isLoading}
                        onClick={() => nextPage && setCurrentPage(nextPage)}
                      >Next</button>
                    </div>
                  </div>
                </aside>

                <section className="panel conversation-panel conversation-detail-panel">
                  {!selectedShipment ? (
                    <div className="empty-state conversation-empty">
                      Select a shipment from the inbox to view its conversation.
                    </div>
                  ) : (
                    <>
                      <div className="panel-heading">
                        <div>
                          <div className="eyebrow">CUSTOMER THREAD</div>
                          <h2>{selectedShipment.awb}</h2>
                          <p>{selectedShipment.reason}</p>
                        </div>
                        <StatusBadge status={selectedShipment.status} />
                      </div>

                      <div className="conversation-customer">
                        <div className={`customer-avatar large ${selectedShipment.color}`}>
                          {selectedShipment.initials}
                        </div>
                        <div>
                          <strong>{selectedShipment.customer}</strong>
                          <span>{selectedShipment.awb} · {selectedShipment.language}</span>
                          <span>Payment: {selectedShipment.paymentMode} · Attempt: {selectedShipment.attemptNo}</span>
                          <span>COD amount: {selectedShipment.amount}</span>
                        </div>
                        <div className="conversation-time">
                          <Clock3 size={14} /> {selectedShipment.time}
                        </div>
                      </div>

                      <div className="message-list" aria-live="polite">
                        {historyLoading && <div className="empty-state">Loading conversation history...</div>}
                        {!historyLoading && messages.length === 0 && (
                          <div className="empty-state">
                            No messages yet. Send a test customer message to start this conversation.
                          </div>
                        )}
                        {!historyLoading && messages.map((item, index) => (
                          <div
                            key={`${selectedShipment.awb}-${index}-${item.time}`}
                            className={`message-row ${item.sender === "customer" ? "customer" : "agent"}`}
                          >
                            <div className="message-bubble">
                              <p>{item.text}</p>
                              <span>{item.time}</span>
                              {item.action && <span>Action: {item.action}</span>}
                              {item.currentStep && <span>Step: {item.currentStep}</span>}
                            </div>
                          </div>
                        ))}
                      </div>

                      {conversationError && (
                        <div className="demo-notice" role="alert">
                          <AlertCircle size={16} />
                          <span>{conversationError}</span>
                        </div>
                      )}

                      <form
                        className="message-composer"
                        onSubmit={(event) => {
                          event.preventDefault();
                          sendMessage();
                        }}
                      >
                        <input
                          type="text"
                          aria-label="Customer test message"
                          placeholder="Type a customer message..."
                          value={message}
                          onChange={(event) => setMessage(event.target.value)}
                          disabled={isSending}
                        />
                        <button
                          type="submit"
                          aria-label="Send message"
                          disabled={isSending || !message.trim()}
                        >
                          {isSending ? "..." : <Send size={17} />}
                        </button>
                      </form>

                      <div className="conversation-actions">
                        <span className="demo-caption">
                          Test messages are processed by the backend agent. Customer delivery is simulated in this workspace.
                        </span>
                      </div>
                    </>
                  )}
                </section>
              </section>
            </>
          )}

          {/* CUSTOMERS PAGE */}
          {activeNav === "Customers" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">WORKSPACE</div>
                  <h1>Customers</h1>
                  <p>Customer information and profiles.</p>
                </div>
              </section>

              <section className="panel" style={{ padding: 24 }}>
                <Users size={30} />

                <h2>Customer records unavailable</h2>

                <p>
                  The current TMS NDR API does not provide customer
                  names, phone numbers, email addresses or customer
                  profiles.
                </p>

                <button
                  className="secondary-button"
                  onClick={() => setActiveNav("Shipments")}
                >
                  View shipments
                </button>
              </section>
            </>
          )}

          {/* ANALYTICS PAGE */}
          {activeNav === "Analytics" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">MANAGEMENT</div>
                  <h1>Analytics</h1>
                  <p>Shipment performance and operational metrics.</p>
                </div>
              </section>

              <section className="stats-grid">
                <StatCard
                  title="Open NDR shipments"
                  value={totalShipments.toLocaleString("en-IN")}
                  change="Live TMS API"
                  icon={Package}
                  color="stat-purple"
                  trend="up"
                />

                <StatCard
                  title="Recovery actions completed"
                  value={
                    metrics
                      ? metrics.recovery_actions_completed.toLocaleString("en-IN")
                      : "—"
                  }
                  change={metrics ? "Verified successful writebacks" : "Loading metrics..."}
                  icon={CheckCircle2}
                  color="stat-green"
                  trend="up"
                />

                <StatCard
                  title="Awaiting resolution"
                  value={
                    metrics
                      ? metrics.awaiting_resolution.toLocaleString("en-IN")
                      : "—"
                  }
                  change={metrics ? "Active conversations" : "Loading metrics..."}
                  icon={Clock3}
                  color="stat-orange"
                  trend="down"
                />

                <StatCard
                  title="RTO prevented"
                  value={
                    metrics && metrics.rto_data_available
                      ? metrics.rto_prevented.toLocaleString("en-IN")
                      : "—"
                  }
                  change={
                    metrics && metrics.rto_data_available
                      ? "Verified RTO outcomes"
                      : "No verified outcome data"
                  }
                  icon={ShieldCheck}
                  color="stat-blue"
                  trend="up"
                />
              </section>

              <section className="demo-notice">
                <AlertCircle size={17} />
                <span>
                  Historical analytics and outcome metrics are not
                  returned by the connected NDR endpoint. Overview
                  chart data is illustrative, not live.
                </span>
              </section>
            </>
          )}

          {/* SETTINGS PAGE */}
          {activeNav === "Settings" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">MANAGEMENT</div>
                  <h1>Settings</h1>
                  <p>Manage dashboard preferences.</p>
                </div>
              </section>

              <section className="panel" style={{ padding: 24 }}>
                <h2>Dashboard preferences</h2>

                <p>
                  These preferences are local to this browser
                  session. They are not saved to the backend.
                </p>

                {[
                  [
                    "notifications",
                    "Show notification indicator",
                    "Controls the notification dot.",
                  ],
                  [
                    "sound",
                    "Sound preference",
                    "Notification sounds are not implemented.",
                  ],
                  [
                    "compactView",
                    "Compact display preference",
                    "Compact layout is not implemented yet.",
                  ],
                ].map(([key, title, description]) => (
                  <div
                    key={key}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 16,
                      padding: "16px 0",
                      borderBottom: "1px solid #e8ebf1",
                    }}
                  >
                    <div>
                      <strong>{title}</strong>
                      <p style={{ margin: "4px 0 0" }}>
                        {description}
                      </p>
                    </div>

                    <input
                      aria-label={title}
                      type="checkbox"
                      checked={settings[key]}
                      onChange={(event) =>
                        setSettings((previous) => ({
                          ...previous,
                          [key]: event.target.checked,
                        }))
                      }
                    />
                  </div>
                ))}

                <p className="demo-caption">
                  Refreshing the page resets these preferences.
                </p>
              </section>
            </>
          )}

          {/* SUPPORT PAGE */}
          {activeNav === "Support" && (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">HELP CENTER</div>
                  <h1>Support</h1>
                  <p>Project support and system health.</p>
                </div>
              </section>

              <section className="panel" style={{ padding: 24 }}>
                <Headphones size={30} />

                <h2>Backend health</h2>

                <p>
                  Check whether the Dellivery NDR Rescue backend
                  is responding.
                </p>

                <button
                  className="secondary-button"
                  onClick={() =>
                    window.open(
                      healthUrl,
                      "_blank",
                      "noopener,noreferrer"
                    )
                  }
                >
                  Check backend health
                </button>
              </section>
            </>
          )}

          {/* OVERVIEW PAGE */}
          {activeNav === "Overview" && (
            <>
              <section className="demo-notice">
                <AlertCircle size={17} />

                <span>
                  Shipment list is connected to the live TMS API.
                  Customer contact details and historical resolution
                  outcomes are not provided by this endpoint. COD
                  amounts are displayed where available.
                </span>
              </section>

              <section className="stats-grid">
                <StatCard
                  title="Total NDR shipments"
                  value={totalShipments.toLocaleString("en-IN")}
                  change="Live API"
                  icon={Package}
                  color="stat-purple"
                  trend="up"
                />

                <StatCard
                  title="Recovery actions completed"
                  value={
                    metrics
                      ? metrics.recovery_actions_completed.toLocaleString("en-IN")
                      : "—"
                  }
                  change={metrics ? "Verified successful writebacks" : "Loading metrics..."}
                  icon={CheckCircle2}
                  color="stat-green"
                  trend="up"
                />

                <StatCard
                  title="Awaiting resolution"
                  value={
                    metrics
                      ? metrics.awaiting_resolution.toLocaleString("en-IN")
                      : "—"
                  }
                  change={metrics ? "Active conversations" : "Loading metrics..."}
                  icon={Clock3}
                  color="stat-orange"
                  trend="down"
                />

                <StatCard
                  title="RTO prevented"
                  value={
                    metrics && metrics.rto_data_available
                      ? metrics.rto_prevented.toLocaleString("en-IN")
                      : "—"
                  }
                  change={
                    metrics && metrics.rto_data_available
                      ? "Verified RTO outcomes"
                      : "No verified outcome data"
                  }
                  icon={ShieldCheck}
                  color="stat-blue"
                  trend="up"
                />
              </section>

              {metricsError && (
                <section className="demo-notice">
                  <AlertCircle size={17} />
                  <span>{metricsError}</span>
                </section>
              )}
                            <section className="analytics-grid">
                <div className="panel performance-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Verified recovery activity</h2>
                      <p>Counts from successful TMS writeback operation records</p>
                    </div>
                  </div>

                  <div className="resolution-list">
                    <div>
                      <span>
                        <i className="resolution-dot purple-dot" />
                        Address updates completed
                      </span>
                      <strong>
                        {metrics
                          ? metrics.address_updates_completed.toLocaleString("en-IN")
                          : "—"}
                      </strong>
                    </div>

                    <div>
                      <span>
                        <i className="resolution-dot orange-dot" />
                        Re-attempts scheduled
                      </span>
                      <strong>
                        {metrics
                          ? metrics.reattempts_scheduled.toLocaleString("en-IN")
                          : "—"}
                      </strong>
                    </div>

                    <div>
                      <span>
                        <i className="resolution-dot purple-dot" />
                        Prepaid conversions
                      </span>
                      <strong>
                        {metrics
                          ? metrics.prepaid_conversions.toLocaleString("en-IN")
                          : "—"}
                      </strong>
                    </div>
                  </div>
                </div>

                <div className="panel resolution-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Operational data quality</h2>
                      <p>Current records in the local project database</p>
                    </div>
                    <ShieldCheck size={20} className="muted-icon" />
                  </div>

                  <div className="resolution-list">
                    <div>
                      <span>Conversations recorded</span>
                      <strong>
                        {metrics
                          ? metrics.total_conversations.toLocaleString("en-IN")
                          : "—"}
                      </strong>
                    </div>

                    <div>
                      <span>Operations needing reconciliation</span>
                      <strong>
                        {metrics
                          ? metrics.uncertain_operations.toLocaleString("en-IN")
                          : "—"}
                      </strong>
                    </div>

                    <div>
                      <span>Verified RTO prevented</span>
                      <strong>
                        {metrics && metrics.rto_data_available
                          ? metrics.rto_prevented.toLocaleString("en-IN")
                          : "Not recorded"}
                      </strong>
                    </div>
                  </div>
                </div>
              </section>

              <section className="panel shipments-panel">
                <div className="panel-heading shipments-heading">
                  <div>
                    <h2>Recent NDR shipments</h2>
                    <p>Track and manage failed delivery attempts</p>
                  </div>

                  <button
                    className="secondary-button compact"
                    onClick={exportShipments}
                  >
                    <Download size={15} /> Export
                  </button>
                </div>

                <div className="table-toolbar">
                  <div className="search-box">
                    <Search size={16} />

                    <input
                      type="text"
                      placeholder="Search by AWB..."
                      value={search}
                      onChange={(event) =>
                        setSearch(event.target.value)
                      }
                    />
                  </div>

                  <div className="filter-control">
                    <Filter size={15} />

                    <select
                      value={filter}
                      onChange={(event) =>
                        setFilter(event.target.value)
                      }
                    >
                      <option value="All">All shipments</option>
                      <option value="Open">Open</option>
                      <option value="Human takeover">
                        Human takeover
                      </option>
                      <option value="Status unavailable">
                        Status unavailable
                      </option>
                    </select>
                  </div>
                </div>

                <div className="table-scroll">
                  <table className="shipment-table">
                    <thead>
                      <tr>
                        <th>SHIPMENT / CUSTOMER</th>
                        <th>NDR REASON</th>
                        <th>LANGUAGE</th>
                        <th>PAYMENT</th>
                        <th>ATTEMPT</th>
                        <th>STATUS</th>
                        <th>COD AMOUNT</th>
                        <th />
                      </tr>
                    </thead>

                    <tbody>
                      {isLoading && (
                        <tr>
                          <td colSpan="8" className="empty-state">
                            Loading shipments from the backend...
                          </td>
                        </tr>
                      )}

                      {!isLoading && loadError && (
                        <tr>
                          <td colSpan="8" className="empty-state">
                            Could not load shipments: {loadError}
                          </td>
                        </tr>
                      )}

                      {!isLoading &&
                        !loadError &&
                        filteredShipments.map((shipment) => (
                          <tr
                            key={shipment.awb}
                            className={
                              selectedShipment?.awb === shipment.awb
                                ? "selected-row"
                                : ""
                            }
                            onClick={() => {
                              selectShipment(shipment);
                              setActiveNav("Conversations");
                            }}
                          >
                            <td>
                              <div className="customer-cell">
                                <div
                                  className={`customer-avatar ${shipment.color}`}
                                >
                                  {shipment.initials}
                                </div>

                                <div>
                                  <strong>{shipment.customer}</strong>
                                  <span>{shipment.awb}</span>
                                </div>
                              </div>
                            </td>

                            <td>{shipment.reason}</td>
                            <td>{shipment.language}</td>
                            <td>{shipment.paymentMode}</td>

                            <td>
                              <div>{shipment.attemptNo}</div>
                              <small>{shipment.time}</small>
                            </td>

                            <td>
                              <StatusBadge status={shipment.status} />
                            </td>

                            <td className="amount-cell">
                              {shipment.amount}
                            </td>

                            <td>
                              <button
                                className="row-action"
                                onClick={(event) => {
                                  event.stopPropagation();
                                  selectShipment(shipment);
                                  setActiveNav("Conversations");
                                }}
                                aria-label="Open conversation"
                              >
                                <ChevronRight size={17} />
                              </button>
                            </td>
                          </tr>
                        ))}

                      {!isLoading &&
                        !loadError &&
                        filteredShipments.length === 0 && (
                          <tr>
                            <td colSpan="8" className="empty-state">
                              No shipments match your search.
                            </td>
                          </tr>
                        )}
                    </tbody>
                  </table>
                </div>

                <div className="table-footer">
                  <span>
                    Showing {filteredShipments.length} of{" "}
                    {shipments.length} shipments on this page
                    {" · "}Page {currentPage} of {totalPages}
                    {" · "}
                    {totalCount.toLocaleString("en-IN")} total open
                    NDR shipments
                  </span>

                  <div className="pagination-controls">
                    <button
                      className="secondary-button compact"
                      type="button"
                      onClick={() => {
                        setCurrentPage((page) =>
                          Math.max(1, page - 1)
                        );

                        setSelectedShipment(null);
                        setMessages([]);
                      }}
                      disabled={currentPage <= 1 || isLoading}
                    >
                      Previous
                    </button>

                    <button
                      className="secondary-button compact"
                      type="button"
                      onClick={() => {
                        if (nextPage) {
                          setCurrentPage(nextPage);
                          setSelectedShipment(null);
                          setMessages([]);
                        }
                      }}
                      disabled={!nextPage || isLoading}
                    >
                      Next
                    </button>
                  </div>
                </div>
              </section>

              <section className="panel conversation-panel">
                {!selectedShipment ? (
                  <div className="empty-state conversation-empty">
                    {isLoading
                      ? "Loading shipment conversation..."
                      : "Select a shipment to view its conversation."}
                  </div>
                ) : (
                  <>
                    <div className="panel-heading">
                      <div>
                        <h2>Conversation preview</h2>
                        <p>
                          Live backend conversation testing
                        </p>
                      </div>

                      <StatusBadge status={selectedShipment.status} />
                    </div>

                    <div className="conversation-customer">
                      <div
                        className={`customer-avatar large ${selectedShipment.color}`}
                      >
                        {selectedShipment.initials}
                      </div>

                      <div>
                        <strong>{selectedShipment.customer}</strong>

                        <span>
                          {selectedShipment.awb} ·{" "}
                          {selectedShipment.language}
                        </span>

                        <span>
                          Payment: {selectedShipment.paymentMode} ·
                          Attempt: {selectedShipment.attemptNo}
                        </span>

                        <span>
                          COD amount: {selectedShipment.amount}
                        </span>
                      </div>

                      <div className="conversation-time">
                        <Clock3 size={14} />
                        {selectedShipment.time}
                      </div>
                    </div>

                    <div className="message-list">
                      {messages.length === 0 && (
                        <div className="empty-state">
                          Send a test message to start or continue this
                          shipment's backend conversation.
                        </div>
                      )}

                      {messages.map((item, index) => (
                        <div
                          key={`${index}-${item.time}`}
                          className={`message-row ${item.sender}`}
                        >
                          <div className="message-bubble">
                            <p>{item.text}</p>

                            <span>{item.time}</span>

                            {item.action && (
                              <span>
                                Action: {item.action}
                              </span>
                            )}

                            {item.currentStep && (
                              <span>
                                Step: {item.currentStep}
                              </span>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>

                    {conversationError && (
                      <div className="demo-notice">
                        <AlertCircle size={16} />
                        <span>{conversationError}</span>
                      </div>
                    )}

                    <form
                      className="message-composer"
                      onSubmit={(event) => {
                        event.preventDefault();
                        sendMessage();
                      }}
                    >
                      <input
                        type="text"
                        placeholder="Enter a test customer message..."
                        value={message}
                        onChange={(event) =>
                          setMessage(event.target.value)
                        }
                        disabled={isSending}
                      />

                      <button
                        type="submit"
                        aria-label="Send message"
                        disabled={isSending || !message.trim()}
                      >
                        {isSending ? "..." : <Send size={17} />}
                      </button>
                    </form>

                    <div className="conversation-actions">
                      <button
                        className="takeover-button"
                        onClick={takeOver}
                      >
                        <UserRound size={16} />
                        Mark for human takeover
                      </button>

                      <span className="demo-caption">
                        Backend messaging connected · Human takeover
                        remains UI-only
                      </span>
                    </div>
                  </>
                )}
              </section>
            </>
          )}

          <footer className="dashboard-footer">
            <span>© 2026 Dellivery NDR Rescue</span>

            <span>
              <span className="live-dot" /> All systems operational
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;