import type { Metadata } from 'next';
import '@fontsource-variable/instrument-sans';
import '@fontsource/barlow-condensed/600.css';
import './styles.css';

export const metadata: Metadata = {
  title: 'Fader | Gestión de equipos de sonido',
  description: 'Panel de trámites para alquiler, reservas y mantenimiento de equipos de sonido.',
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><body>{children}</body></html>;
}

