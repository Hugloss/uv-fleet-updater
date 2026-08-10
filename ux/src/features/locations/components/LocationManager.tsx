import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useMutationBusy, useMutationIdentity } from "@/app/ApiClientProvider";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import type { BrowseResult } from "@/domain/api/models";
import { useAddLocation } from "@/features/locations/hooks/useAddLocation";
import { useFolderBrowser } from "@/features/locations/hooks/useFolderBrowser";
import { useRemoveLocation } from "@/features/locations/hooks/useRemoveLocation";

interface LocationManagerProps {
  locations: string[];
  actionsDisabled?: boolean;
}

export function LocationManager({ locations, actionsDisabled = false }: LocationManagerProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const busy = useMutationBusy();
  const browserState = useFolderBrowser(open);
  const browser = browserState.resource.data;
  useMutationIdentity("locations", browser?.path ?? null);
  const addLocation = useAddLocation();
  const removeLocation = useRemoveLocation();
  const disabled = actionsDisabled || busy;

  async function addCurrent() {
    if (browser === null) return;
    const result = await addLocation.add(browser.path);
    if (result.outcome === "saved" || result.outcome === "saved-refresh-required") setOpen(false);
  }

  return (
    <section className="panel">
      <div className="section-heading">
        <div><span className="eyebrow">{t("locations.eyebrow")}</span><h2>{t("locations.title")}</h2></div>
        <button className="button button--secondary" type="button" disabled={disabled} onClick={() => setOpen(true)}>
          {t("locations.addFolder")}
        </button>
      </div>
      {browserState.resource.failure ? <ErrorBanner message={browserState.resource.failure.message} /> : null}
      <div className="location-list">
        {locations.map((location) => (
          <div className="location-row" key={location}>
            <code>{location}</code>
            <button className="text-button" type="button" disabled={disabled} onClick={() => void removeLocation.remove(location)}>
              {t("locations.remove")}
            </button>
          </div>
        ))}
      </div>
      {open && browser !== null ? (
        <FolderBrowser browser={browser} onBrowse={browserState.browse} onClose={() => setOpen(false)} onUse={addCurrent} disabled={disabled} />
      ) : null}
    </section>
  );
}

interface FolderBrowserProps {
  browser: BrowseResult;
  onBrowse: (path?: string) => void;
  onClose: () => void;
  onUse: () => Promise<void>;
  disabled: boolean;
}

function FolderBrowser({ browser, onBrowse, onClose, onUse, disabled }: FolderBrowserProps) {
  const { t } = useTranslation();
  return (
    <div className="folder-browser" role="dialog" aria-modal="true" aria-label={t("locations.dialogLabel")}>
      <div className="section-heading">
        <div><span className="eyebrow">{t("locations.chooseFolder")}</span><code>{browser.path}</code></div>
        <button className="text-button" type="button" onClick={onClose}>{t("locations.close")}</button>
      </div>
      <div className="folder-list">
        {browser.parent ? <button type="button" onClick={() => onBrowse(browser.parent ?? undefined)}>{t("locations.parent")}</button> : null}
        {browser.directories.map((directory) => (
          <button type="button" key={directory} onClick={() => onBrowse(directory)}>{directory.split(/[\\/]/).at(-1)}</button>
        ))}
      </div>
      <button className="button button--primary" type="button" disabled={disabled} onClick={() => void onUse()}>{t("locations.useFolder")}</button>
    </div>
  );
}
