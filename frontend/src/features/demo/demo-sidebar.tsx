import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, useLocation } from "react-router-dom";

const sidebarIcons = {
  menu: "M4 6h16M4 12h16M4 18h16",
  specialties: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  patients:
    "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M22 21v-2a4 4 0 0 0-3-4M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm4-3a3.5 3.5 0 0 1 0 7",
  subscription:
    "M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8Zm0 2h18M7 14h3",
  administration:
    "M3 21h18M5 21V7l7-4 7 4v14M10 21v-5h4v5M9 9h.01M15 9h.01M9 13h.01M15 13h.01",
  visibility:
    "M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  assignments:
    "M9 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 5V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v1a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1Zm0 9 2 2 4-5",
  signOut: "M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4m5-12 4 4-4 4m4-4H9",
};

const clinicLinks = [
  { to: "/", label: "demo.specialties.all", icon: "specialties" },
  { to: "/patients", label: "demo.directory.title", icon: "patients" },
  {
    to: "/app/billing",
    label: "demo.billing.subscription",
    icon: "subscription",
  },
] as const;

const clinicAdminSections = [
  {
    id: "specialty-visibility",
    label: "demo.visibility.title",
    icon: "visibility",
  },
  {
    id: "doctor-assignments",
    label: "demo.admin.assignments",
    icon: "assignments",
  },
] as const;

function SidebarIcon({ name }: { name: keyof typeof sidebarIcons }) {
  return (
    <svg
      className="demo-sidebar-icon"
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={sidebarIcons[name]} />
    </svg>
  );
}

function SidebarLinkLabel({
  icon,
  label,
}: {
  icon: keyof typeof sidebarIcons;
  label: string;
}) {
  return (
    <>
      <SidebarIcon name={icon} />
      <span className="demo-sidebar-label">{label}</span>
    </>
  );
}

export type DemoSignOutAction = {
  run: () => void;
  disabled: boolean;
  error: Error | null;
};

export function DemoSidebar({
  canManageClinic,
  signOutAction,
}: {
  canManageClinic: boolean;
  signOutAction: DemoSignOutAction;
}) {
  const { t } = useTranslation();
  const { hash, pathname } = useLocation();
  const [desktopOpen, setDesktopOpen] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);
  const desktopAction = t(
    desktopOpen ? "demo.navigation.collapse" : "demo.navigation.expand",
  );

  function closeMenu() {
    if (!mobileOpen) return;
    setMobileOpen(false);
    document.getElementById("content")?.focus({ preventScroll: true });
  }

  return (
    <aside className="demo-sidebar" data-desktop-open={desktopOpen}>
      <div className="demo-sidebar-header">
        <button
          className="demo-sidebar-menu demo-sidebar-desktop-toggle"
          type="button"
          aria-label={desktopAction}
          aria-expanded={desktopOpen}
          aria-controls="demo-sidebar-navigation"
          onClick={() => setDesktopOpen(!desktopOpen)}
          title={desktopAction}
        >
          <SidebarIcon name="menu" />
        </button>
        <button
          className="demo-sidebar-menu demo-sidebar-toggle"
          type="button"
          aria-label={t("demo.navigation.menu")}
          aria-expanded={mobileOpen}
          aria-controls="demo-sidebar-navigation"
          onClick={() => setMobileOpen(!mobileOpen)}
        >
          <SidebarIcon name="menu" />
        </button>
        <Link className="demo-sidebar-brand" to="/" onClick={closeMenu}>
          {t("ui.app")}
        </Link>
      </div>
      <nav
        id="demo-sidebar-navigation"
        className="demo-sidebar-navigation"
        aria-label={t("demo.navigation.clinic")}
        data-open={mobileOpen}
      >
        <ul>
          {clinicLinks.map(({ to, label, icon }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={to === "/"}
                aria-label={t(label)}
                title={desktopOpen ? undefined : t(label)}
                onClick={closeMenu}
              >
                <SidebarLinkLabel icon={icon} label={t(label)} />
              </NavLink>
            </li>
          ))}
          {canManageClinic && (
            <li className="demo-sidebar-admin">
              <Link
                to="/clinic-admin"
                aria-label={t("demo.admin.title")}
                title={desktopOpen ? undefined : t("demo.admin.title")}
                aria-current={
                  pathname === "/clinic-admin" && !hash ? "page" : undefined
                }
                onClick={closeMenu}
              >
                <SidebarLinkLabel
                  icon="administration"
                  label={t("demo.admin.title")}
                />
              </Link>
              <ul className="demo-sidebar-subnav">
                {clinicAdminSections.map(({ id, label, icon }) => (
                  <li key={id}>
                    <Link
                      to={`/clinic-admin#${id}`}
                      aria-label={t(label)}
                      title={desktopOpen ? undefined : t(label)}
                      aria-current={
                        pathname === "/clinic-admin" && hash === `#${id}`
                          ? "location"
                          : undefined
                      }
                      onClick={closeMenu}
                    >
                      <SidebarLinkLabel icon={icon} label={t(label)} />
                    </Link>
                  </li>
                ))}
              </ul>
            </li>
          )}
        </ul>
        <div className="demo-sidebar-footer">
          <button
            className="demo-sidebar-signout"
            type="button"
            aria-label={t("demo.signOut")}
            aria-describedby={
              signOutAction.error ? "demo-signout-error" : undefined
            }
            title={desktopOpen ? undefined : t("demo.signOut")}
            disabled={signOutAction.disabled}
            onClick={signOutAction.run}
          >
            <SidebarLinkLabel icon="signOut" label={t("demo.signOut")} />
          </button>
        </div>
      </nav>
    </aside>
  );
}
