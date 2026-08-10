import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api } from "@/api/client";
import type { BrowseResult } from "@/api/models";
import { ErrorBanner } from "@/components/ErrorBanner";

interface LocationManagerProps {
  locations: string[];
  onChanged: (locations: string[]) => void;
  actionsDisabled?: boolean;
}

export function LocationManager({ locations, onChanged, actionsDisabled = false }: LocationManagerProps) {
  const { t } = useTranslation();
  const [browser, setBrowser] = useState<BrowseResult | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const browse = useCallback(
    async (path?: string) => {
      try {
        setBrowser(await api.browse(path));
        setError(null);
      } catch {
        setError(t("errors.folderBrowse"));
      }
    },
    [t],
  );

  useEffect(() => {
    if (open) void browse();
  }, [browse, open]);

  async function addCurrent() {
    if (browser === null) return;
    try {
      const result = await api.addLocation(browser.path);
      onChanged(result.locations);
      setOpen(false);
      setError(null);
    } catch {
      setError(t("errors.folderAdd"));
    }
  }

  async function remove(path: string) {
    try {
      const result = await api.removeLocation(path);
      onChanged(result.locations);
      setError(null);
    } catch {
      setError(t("errors.folderRemove"));
    }
  }

  return (
    <section className="panel">
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("locations.eyebrow")}</span>
          <h2>{t("locations.title")}</h2>
        </div>
        <button className="button button--secondary" type="button" disabled={actionsDisabled} onClick={() => setOpen(true)}>
          {t("locations.addFolder")}
        </button>
      </div>
      {error ? <ErrorBanner message={error} /> : null}
      <div className="location-list">
        {locations.map((location) => (
          <div className="location-row" key={location}>
            <code>{location}</code>
            <button className="text-button" type="button" disabled={actionsDisabled} onClick={() => void remove(location)}>
              {t("locations.remove")}
            </button>
          </div>
        ))}
      </div>
      {open && browser !== null ? (
        <FolderBrowser browser={browser} onBrowse={browse} onClose={() => setOpen(false)} onUse={addCurrent} />
      ) : null}
    </section>
  );
}

interface FolderBrowserProps {
  browser: BrowseResult;
  onBrowse: (path?: string) => Promise<void>;
  onClose: () => void;
  onUse: () => Promise<void>;
}

function FolderBrowser({ browser, onBrowse, onClose, onUse }: FolderBrowserProps) {
  const { t } = useTranslation();
  return (
    <div className="folder-browser" role="dialog" aria-modal="true" aria-label={t("locations.dialogLabel")}>
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t("locations.chooseFolder")}</span>
          <code>{browser.path}</code>
        </div>
        <button className="text-button" type="button" onClick={onClose}>{t("locations.close")}</button>
      </div>
      <div className="folder-list">
        {browser.parent ? (
          <button type="button" onClick={() => void onBrowse(browser.parent ?? undefined)}>
            {t("locations.parent")}
          </button>
        ) : null}
        {browser.directories.map((directory) => (
          <button type="button" key={directory} onClick={() => void onBrowse(directory)}>
            {directory.split(/[\\/]/).at(-1)}
          </button>
        ))}
      </div>
      <button className="button button--primary" type="button" onClick={() => void onUse()}>
        {t("locations.useFolder")}
      </button>
    </div>
  );
}
