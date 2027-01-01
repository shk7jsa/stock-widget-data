import { domToReact } from 'html-react-parser';
import Script from 'next/script';
import { getPresentation } from './presentation-source';

export default function PresentationPage() {
  return (
    <>
      {domToReact(getPresentation().body)}
      <Script src="/presentation-runtime.js" strategy="afterInteractive" />
    </>
  );
}
