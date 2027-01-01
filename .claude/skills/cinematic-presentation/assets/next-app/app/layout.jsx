import { getPresentation } from './presentation-source';
import '../style.css';
import '../opening.css';

export function generateMetadata() {
  return { title: getPresentation().title };
}

export default function RootLayout({ children }) {
  const { lang, theme } = getPresentation();
  return (
    <html lang={lang} data-theme={theme}>
      <body>{children}</body>
    </html>
  );
}
