import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { hayCognito } from '../config';
import CodigoQR from '../features/auth/CodigoQR';
import { INICIO_POR_ROL, useAuth, type ResultadoLogin } from '../features/auth/contextoAuth';
import './login.css';

const CLAVE_MINIMA = 12;

type Pendiente = Exclude<ResultadoLogin, { paso: 'listo' }>;

/**
 * Inicio de sesion del personal (operador o gerente) con Cognito.
 * Pasos: correo y clave → (cuenta nueva: elegir clave y registrar la app autenticadora) →
 * codigo de la app autenticadora → validacion del rol → pantalla del rol.
 */
export default function Login() {
  const { sesion, iniciarSesion, responderPaso } = useAuth();
  const navigate = useNavigate();
  // Rol elegido en el menú de la portada (?rol=operador|gerente). Sin él, entra con el rol de su cuenta.
  const [params] = useSearchParams();
  const rolPedido = params.get('rol') === 'gerente' ? 'gerente' : params.get('rol') === 'operador' ? 'operador' : null;
  const [correo, setCorreo] = useState('');
  const [clave, setClave] = useState('');
  const [repetida, setRepetida] = useState('');
  const [codigo, setCodigo] = useState('');
  const [verClave, setVerClave] = useState(false);
  const [pendiente, setPendiente] = useState<Pendiente | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  if (sesion?.rol) return <Navigate to={INICIO_POR_ROL[sesion.rol]} replace />;

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (pendiente?.paso === 'nueva_clave') {
      if (clave.length < CLAVE_MINIMA) return setError(`La clave debe tener al menos ${CLAVE_MINIMA} caracteres.`);
      if (clave !== repetida) return setError('Las claves no coinciden.');
    }
    setEnviando(true);
    try {
      const r = !pendiente
        ? await iniciarSesion(correo.trim(), clave)
        : await responderPaso(pendiente.paso === 'nueva_clave' ? clave : codigo.trim());
      if (r.paso === 'listo') {
        // Elegir "Operador" lleva a la gestión (también al gerente). La cuenta manda: un operador que
        // elige "Gerente" entra a su propia pantalla; la ruta del gerente igual está protegida.
        navigate(INICIO_POR_ROL[rolPedido === 'operador' ? 'operador' : r.rol], { replace: true });
      } else {
        setPendiente(r);
        setCodigo('');
      }
    } catch (err) {
      setError(mensajeDeError(err));
    } finally {
      setEnviando(false);
    }
  }

  function volver() {
    setPendiente(null);
    setClave('');
    setRepetida('');
    setCodigo('');
    setError(null);
  }

  const paso = pendiente?.paso ?? 'credenciales';
  const titulo = {
    credenciales: rolPedido === 'gerente' ? 'Acceso gerente' : rolPedido === 'operador' ? 'Acceso operador' : 'Acceso municipalidad',
    nueva_clave: 'Elige tu clave',
    configurar_totp: 'Activa la verificación',
    codigo: 'Verificación en dos pasos',
  }[paso];
  const textoBoton = {
    credenciales: 'Entrar',
    nueva_clave: 'Guardar clave',
    configurar_totp: 'Activar y entrar',
    codigo: 'Confirmar',
  }[paso];

  return (
    <div className="lg-pagina">
      <form className="lg-tarjeta" onSubmit={enviar}>
        <div className="lg-marca">
          <svg width="36" height="36" viewBox="0 0 48 48" fill="none" aria-hidden="true">
            <circle cx="24" cy="24" r="24" fill="#2563EB" />
            <text x="24" y="31" textAnchor="middle" fontSize="20" fontWeight="bold" fill="white" fontFamily="system-ui">K</text>
          </svg>
          <div>
            <div className="lg-marca-nombre">Kiritos</div>
            <div className="lg-marca-sub">Gestión de emergencias</div>
          </div>
        </div>

        <h1 className="lg-titulo">{titulo}</h1>

        {!hayCognito && (
          <p className="lg-error">
            El inicio de sesión no está configurado. Define <code>VITE_COGNITO_USER_POOL_ID</code> y{' '}
            <code>VITE_COGNITO_CLIENT_ID</code> en <code>frontend/.env</code> y reinicia el servidor.
          </p>
        )}

        {paso === 'credenciales' && (
          <>
            <p className="lg-texto">
              {rolPedido ? 'Ingresa con tu cuenta de la municipalidad.' : 'Solo para personal de la municipalidad (operador o gerente).'}
            </p>
            <label className="lg-campo">
              <span className="lg-etiqueta">Correo</span>
              <input className="lg-input" type="email" autoComplete="username" required autoFocus
                value={correo} onChange={(e) => setCorreo(e.target.value)} />
            </label>
            <label className="lg-campo">
              <span className="lg-etiqueta">Clave</span>
              <span className="lg-clave-fila">
                <input className="lg-input" type={verClave ? 'text' : 'password'} autoComplete="current-password" required
                  value={clave} onChange={(e) => setClave(e.target.value)} />
                <button type="button" className="lg-ver" onClick={() => setVerClave((v) => !v)}>
                  {verClave ? 'Ocultar' : 'Ver'}
                </button>
              </span>
            </label>
          </>
        )}

        {pendiente?.paso === 'nueva_clave' && (
          <>
            <p className="lg-texto">
              Es tu primer ingreso. Elige una clave nueva de al menos {CLAVE_MINIMA} caracteres, con mayúscula,
              minúscula, número y símbolo.
            </p>
            <label className="lg-campo">
              <span className="lg-etiqueta">Clave nueva</span>
              <input className="lg-input" type="password" autoComplete="new-password" required autoFocus
                value={clave} onChange={(e) => setClave(e.target.value)} />
            </label>
            <label className="lg-campo">
              <span className="lg-etiqueta">Repite la clave</span>
              <input className="lg-input" type="password" autoComplete="new-password" required
                value={repetida} onChange={(e) => setRepetida(e.target.value)} />
            </label>
          </>
        )}

        {pendiente?.paso === 'configurar_totp' && (
          <>
            <p className="lg-texto">
              Escanea el código con una app autenticadora (Google Authenticator, Authy, Microsoft Authenticator)
              y escribe el código de 6 dígitos que te muestre.
            </p>
            <CodigoQR texto={pendiente.uri} />
            <p className="lg-texto" style={{ marginBottom: 6 }}>¿No puedes escanear? Escribe esta clave en la app:</p>
            <div className="lg-secreto">{pendiente.secreto}</div>
            <label className="lg-campo">
              <span className="lg-etiqueta">Código de 6 dígitos</span>
              <input className="lg-input lg-input-codigo" inputMode="numeric" autoComplete="one-time-code" required
                maxLength={6} pattern="[0-9]{6}" value={codigo} onChange={(e) => setCodigo(e.target.value)} />
            </label>
          </>
        )}

        {pendiente?.paso === 'codigo' && (
          <>
            <p className="lg-texto">Escribe el código de 6 dígitos de tu app autenticadora.</p>
            <label className="lg-campo">
              <span className="lg-etiqueta">Código</span>
              <input className="lg-input lg-input-codigo" inputMode="numeric" autoComplete="one-time-code" required autoFocus
                maxLength={6} pattern="[0-9]{6}" value={codigo} onChange={(e) => setCodigo(e.target.value)} />
            </label>
          </>
        )}

        {error && <p role="alert" className="lg-error">{error}</p>}

        <button className="lg-boton" type="submit" disabled={enviando || !hayCognito}>
          {enviando ? 'Verificando…' : textoBoton}
        </button>

        <p className="lg-pie">
          {pendiente ? (
            <a href="#volver" onClick={(e) => { e.preventDefault(); volver(); }}>← Empezar de nuevo</a>
          ) : (
            <>
              <Link to="/">← Volver al mapa</Link>
              {rolPedido && (
                <>
                  {' · '}
                  <Link to={`/municipalidad/login?rol=${rolPedido === 'gerente' ? 'operador' : 'gerente'}`} replace>
                    {rolPedido === 'gerente' ? 'Soy operador' : 'Soy gerente'}
                  </Link>
                </>
              )}
            </>
          )}
        </p>
      </form>
    </div>
  );
}

/** Mensajes en español para los errores más comunes de Cognito. */
function mensajeDeError(err: unknown): string {
  const nombre = err instanceof Error ? err.name : '';
  switch (nombre) {
    case 'NotAuthorizedException':
      return 'Correo o clave incorrectos.';
    case 'CodeMismatchException':
    case 'EnableSoftwareTokenMFAException':
      return 'El código no es correcto. Revisa que la hora de tu teléfono sea la actual.';
    case 'ExpiredCodeException':
      return 'El código venció. Escribe el siguiente.';
    case 'InvalidPasswordException':
      return 'La clave no cumple los requisitos.';
    case 'TooManyRequestsException':
    case 'LimitExceededException':
      return 'Demasiados intentos. Espera unos minutos e inténtalo de nuevo.';
    default:
      return err instanceof Error ? err.message : 'No se pudo iniciar sesión.';
  }
}
