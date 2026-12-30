import { ButtonLink } from '../components/Button';
import { Notice } from '../components/Notice';
import { Page } from '../components/Page';

export function NotFound() {
  return (
    <Page title="Page not found">
      <Notice
        heading="h1"
        title="There’s nothing at this address"
        actions={
          <ButtonLink look="dark" to="/">
            Go to the start
          </ButtonLink>
        }
      >
        The link may be old, or the address may have a typing mistake.
      </Notice>
    </Page>
  );
}
