import { render, type RenderResult } from "@testing-library/react";

import { ApiClientProvider } from "@/app/ApiClientProvider";
import { App } from "@/app/App";
import { AppBootstrapProvider } from "@/app/bootstrap/AppBootstrapProvider";
import { FleetRunProvider } from "@/app/FleetRunProvider";
import { InMemoryApiClient, type InMemoryApiSeed } from "@/testing/InMemoryApiClient";
import "@/i18n/setup";

export interface ServiceFreeAppFixture {
  client: InMemoryApiClient;
  view: RenderResult;
}

export function renderServiceFreeApp(seed: InMemoryApiSeed = {}): ServiceFreeAppFixture {
  const client = new InMemoryApiClient(seed);
  const view = render(
    <ApiClientProvider client={client}>
      <AppBootstrapProvider>
        <FleetRunProvider>
          <App />
        </FleetRunProvider>
      </AppBootstrapProvider>
    </ApiClientProvider>,
  );
  return { client, view };
}
