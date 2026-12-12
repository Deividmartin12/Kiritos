/**
 * GestionOperadores.tsx — ruta /municipalidad/gerente/operadores (solo gerente)
 * CRUD de las cuentas de operadores, que viven en Cognito (grupo `operador`).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { hayApi } from '../config';
import { api } from '../services/api';
import type { Operador } from '../types';
import './gestion.css';

type Dialogo =
  | { tipo: 'nuevo' }
  | { tipo: 'editar'; operador: Operador }
  | { tipo: 'eliminar'; operador: Operador };

const esInvitado = (o: Operador) => o.estado === 'FORCE_CHANGE_PASSWORD';

function fecha(iso: string): string {
  return new Date(iso).toLocaleDateString('es-PE', { day: '2-digit', month: 'short', year: 'numeric' });
}

function mensaje(e: unknown): string {
  return e instanceof Error ? e.message : 'No se pudo completar la acción.';
}

// ─── Diálogo de alta / edición ────────────────────────────────────────────────
function FormularioOperador({
  inicial, onCerrar, onGuardado,
}: { inicial?: Operador; onCerrar: () => void; onGuardado: (aviso: string) => void }) {
  const [correo, setCorreo] = useState(inicial?.correo ?? '');
  const [nombre, setNombre] = useState(inicial?.nombre ?? '');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setError(null);
    try {
      if (inicial) {
        await api.actualizarOperador(inicial.correo, { nombre: nombre.trim() });
        onGuardado('Operador actualizado.');
      } else {
        await api.crearOperador(correo.trim(), nombre.trim() || null);
        onGuardado(`Invitación enviada a ${correo.trim()}.`);
      }
    } catch (err) {
      setError(mensaje(err));
      setEnviando(false);
    }
  }

  return (
    <div className="ge-overlay" role="dialog" aria-modal="true">
      <form className="ge-modal" onSubmit={enviar} style={{ maxWidth: 440 }}>
        <div className="ge-modal-head">
          <h2 className="ge-modal-h2">{inicial ? 'Editar operador' : 'Nuevo operador'}</h2>
          <button type="button" className="ge-cerrar" onClick={onCerrar} aria-label="Cerrar">✕</button>
        </div>
        <div className="ge-modal-body">
          <label className="ge-bloque">
            <span className="ge-bloque-label">Correo</span>
            <input className="ge-search" type="email" required disabled={!!inicial} autoFocus={!inicial}
              value={correo} onChange={(e) => setCorreo(e.target.value)} />
          </label>
          <label className="ge-bloque">
            <span className="ge-bloque-label">Nombre {inicial ? '' : '(opcional)'}</span>
            <input className="ge-search" type="text" maxLength={100} required={!!inicial} autoFocus={!!inicial}
              value={nombre} onChange={(e) => setNombre(e.target.value)} />
          </label>
          {!inicial && (
            <p className="ge-bloque-texto" style={{ color: '#64748b' }}>
              Cognito enviará a este correo una clave temporal. La persona elegirá su clave y activará la
              verificación en dos pasos en su primer ingreso.
            </p>
          )}
          {error && <p role="alert" style={{ color: '#dc2626', margin: 0 }}>{error}</p>}
        </div>
        <div className="ge-modal-pie">
          <button type="button" className="ge-btn-cancelar" onClick={onCerrar}>Cancelar</button>
          <button type="submit" className="ge-btn-guardar" disabled={enviando}>
            {enviando ? 'Guardando…' : inicial ? 'Guardar' : 'Crear e invitar'}
          </button>
        </div>
      </form>
    </div>
  );
}

// ─── Confirmación de borrado ──────────────────────────────────────────────────
function ConfirmarEliminar({
  operador, onCerrar, onEliminado,
}: { operador: Operador; onCerrar: () => void; onEliminado: (aviso: string) => void }) {
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function eliminar() {
    setEnviando(true);
    setError(null);
    try {
      await api.eliminarOperador(operador.correo);
      onEliminado(`Operador ${operador.correo} eliminado.`);
    } catch (err) {
      setError(mensaje(err));
      setEnviando(false);
    }
  }

  return (
    <div className="ge-overlay" role="alertdialog" aria-modal="true">
      <div className="ge-modal" style={{ maxWidth: 420 }}>
        <div className="ge-modal-head"><h2 className="ge-modal-h2">Eliminar operador</h2></div>
        <div className="ge-modal-body">
          <p className="ge-bloque-texto">
            Se eliminará la cuenta de <strong>{operador.nombre ?? operador.correo}</strong> ({operador.correo}) y
            perderá el acceso. Esta acción no se puede deshacer. Si solo quieres quitarle el acceso por un tiempo,
            usa «Deshabilitar».
          </p>
          {error && <p role="alert" style={{ color: '#dc2626', margin: 0 }}>{error}</p>}
        </div>
        <div className="ge-modal-pie">
          <button className="ge-btn-cancelar" onClick={onCerrar}>Cancelar</button>
          <button className="ge-btn-guardar" style={{ background: '#dc2626' }} onClick={eliminar} disabled={enviando}>
            {enviando ? 'Eliminando…' : 'Eliminar'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Página ───────────────────────────────────────────────────────────────────
export default function GestionOperadores() {
  const [operadores, setOperadores] = useState<Operador[]>([]);
  const [cargando, setCargando] = useState(hayApi);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [dialogo, setDialogo] = useState<Dialogo | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [busqueda, setBusqueda] = useState('');

  const cargar = useCallback(async () => {
    if (!hayApi) return;
    setCargando(true);
    setError(null);
    try {
      setOperadores(await api.listarOperadores());
    } catch (e) {
      setError(mensaje(e));
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { void cargar(); }, [cargar]);

  async function accion(correo: string, tarea: () => Promise<unknown>, exito: string) {
    setOcupado(correo);
    setError(null);
    try {
      await tarea();
      setAviso(exito);
      await cargar();
    } catch (e) {
      setError(mensaje(e));
    } finally {
      setOcupado(null);
    }
  }

  function terminado(texto: string) {
    setDialogo(null);
    setAviso(texto);
    void cargar();
  }

  const q = busqueda.trim().toLowerCase();
  const visibles = operadores.filter(
    (o) => !q || o.correo.toLowerCase().includes(q) || (o.nombre ?? '').toLowerCase().includes(q),
  );

  return (
    <div className="ge-pagina">
      <header className="ge-header">
        <div className="ge-header-id">
          <div>
            <span className="ge-titulo">Operadores</span>
            <span className="ge-sub">Cuentas del personal · Kiritos</span>
          </div>
        </div>
        <div className="ge-header-nav">
          <Link to="/municipalidad/gerente" className="ge-nav-link">← Dashboard</Link>
          <Link to="/municipalidad/operador" className="ge-nav-link">Gestión</Link>
        </div>
      </header>

      <div className="ge-toolbar">
        <input className="ge-search" type="search" placeholder="Buscar por nombre o correo…"
          value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
        <button className="ge-btn-guardar" onClick={() => { setAviso(null); setDialogo({ tipo: 'nuevo' }); }} disabled={!hayApi}>
          + Nuevo operador
        </button>
        <span className="ge-conteo">{visibles.length} operador{visibles.length !== 1 ? 'es' : ''}</span>
      </div>

      {!hayApi && (
        <p className="ge-empty">Para gestionar operadores conecta el backend: define <code>VITE_API_URL</code> en <code>frontend/.env</code>.</p>
      )}
      {error && <p role="alert" className="ge-empty" style={{ color: '#dc2626' }}>{error}</p>}
      {aviso && <p role="status" className="ge-empty" style={{ color: '#16a34a', padding: '8px' }}>{aviso}</p>}
      {cargando && <p className="ge-empty">Cargando operadores…</p>}

      {hayApi && !cargando && (
        <div className="ge-tabla-wrapper">
          <table className="ge-tabla">
            <thead>
              <tr>
                <th className="ge-th">Nombre</th>
                <th className="ge-th">Correo</th>
                <th className="ge-th">Estado</th>
                <th className="ge-th">Creado</th>
                <th className="ge-th">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {visibles.map((o) => (
                <tr key={o.correo} className={`ge-fila ${!o.habilitado ? 'ge-fila-off' : ''}`}>
                  <td className="ge-td">{o.nombre ?? '—'}</td>
                  <td className="ge-td">{o.correo}</td>
                  <td className="ge-td">
                    <span className="ge-badge" style={{ color: !o.habilitado ? '#64748b' : esInvitado(o) ? '#d97706' : '#16a34a' }}>
                      {!o.habilitado ? 'Deshabilitado' : esInvitado(o) ? 'Invitado' : 'Activo'}
                    </span>
                  </td>
                  <td className="ge-td">{fecha(o.creado)}</td>
                  <td className="ge-td" style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    <button className="ge-btn-ver" disabled={ocupado === o.correo} onClick={() => { setAviso(null); setDialogo({ tipo: 'editar', operador: o }); }}>Editar</button>
                    <button className="ge-btn-ver" disabled={ocupado === o.correo}
                      onClick={() => accion(o.correo, () => api.actualizarOperador(o.correo, { habilitado: !o.habilitado }), o.habilitado ? 'Operador deshabilitado y sus sesiones cerradas.' : 'Operador habilitado.')}>
                      {o.habilitado ? 'Deshabilitar' : 'Habilitar'}
                    </button>
                    {esInvitado(o) && (
                      <button className="ge-btn-ver" disabled={ocupado === o.correo}
                        onClick={() => accion(o.correo, () => api.reenviarInvitacion(o.correo), `Invitación reenviada a ${o.correo}.`)}>
                        Reenviar invitación
                      </button>
                    )}
                    <button className="ge-btn-ver" style={{ color: '#dc2626', borderColor: '#fecaca', background: '#fef2f2' }}
                      disabled={ocupado === o.correo} onClick={() => { setAviso(null); setDialogo({ tipo: 'eliminar', operador: o }); }}>
                      Eliminar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {visibles.length === 0 && !error && (
            <p className="ge-empty">{operadores.length === 0 ? 'Aún no hay operadores. Crea el primero con «Nuevo operador».' : 'Sin resultados.'}</p>
          )}
        </div>
      )}

      {dialogo?.tipo === 'nuevo' && <FormularioOperador onCerrar={() => setDialogo(null)} onGuardado={terminado} />}
      {dialogo?.tipo === 'editar' && (
        <FormularioOperador inicial={dialogo.operador} onCerrar={() => setDialogo(null)} onGuardado={terminado} />
      )}
      {dialogo?.tipo === 'eliminar' && (
        <ConfirmarEliminar operador={dialogo.operador} onCerrar={() => setDialogo(null)} onEliminado={terminado} />
      )}
    </div>
  );
}
