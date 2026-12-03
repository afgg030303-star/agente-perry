// Agente Perry · MCP de cada empresa, con login (mejora 1, a partir de sesion-04/madrid-ahora del curso).
//
// Diferencia con mi MCP de Render (Python, token fijo, solo los datos públicos de Online Retail II):
//   - Aquí cada empresa entra con SU cuenta de la web (login de Supabase Auth) y cada herramienta
//     lee como esa empresa: la RLS de ventas_empresa e inventario decide qué filas ve.
//   - Son los datos que cada empresa sube por CSV en la web, en su propio formato. Cualquier empresa
//     nueva que suba sus ventas las ve aquí sin tocar nada.
//   - Las cuentas las hace el código, con la MISMA fórmula que el panel de la web (función analizar
//     de web/index.html): la IA recibe el semáforo y las cantidades ya calculadas, no las calcula.
//
// Piezas (las de la guía oficial, https://supabase.com/docs/guides/ai-tools/byo-mcp):
//   withOAuthProtectedResource  dice al cliente dónde iniciar sesión (401 con WWW-Authenticate)
//   withSupabase({auth:'user'})  comprueba el token del usuario y da un cliente con su RLS
//   el manejador MCP             las tres herramientas, solo de lectura
//
// Ninguna clave en este archivo: withSupabase usa la URL y la clave publicable que Supabase pone en
// la función. Nunca la clave secreta. Se despliega con la verificación de JWT apagada (el token lo
// comprueba withSupabase dentro). Versiones: las del ejemplo del docente (probadas el 25/11/2026).
import 'jsr:@supabase/functions-js@2.108.2/edge-runtime.d.ts'

import { createMcpHandler, McpServer } from 'npm:@modelcontextprotocol/server@2.4.0'
import type { CallToolResult } from 'npm:@modelcontextprotocol/server@2.4.0'
import { pipeline } from 'npm:@supabase/middleware@1.0.0'
import { withOAuthProtectedResource, withSupabase, type SupabaseContext } from 'npm:@supabase/server@1.9.2'
import { z } from 'npm:zod@4.6.7'

// Mi modelo en Render (público: lo usa también la web). Se puede cambiar con el secreto API_MODELO.
const API_MODELO = (Deno.env.get('API_MODELO') ?? 'https://agente-perry.onrender.com').replace(/\/+$/, '')

// Los mismos parámetros que el panel de la web.
const SEMANAS_MEDIA = 8     // historial mínimo y ventana de la variabilidad
const Z_SERVICIO = 1.65     // stock de seguridad para cubrir el 95 % de las semanas
const MAX_SEMANAS = 260     // lo máximo que acepta /predict

const CORS: Record<string, string> = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers':
    'Authorization, Content-Type, Accept, Mcp-Protocol-Version, Mcp-Session-Id, Mcp-Method, Mcp-Name',
  'Access-Control-Expose-Headers': 'WWW-Authenticate, Mcp-Session-Id',
}

const SOLO_LEER = { readOnlyHint: true, destructiveHint: false, openWorldHint: false }

// ---------- Ayudantes (no son herramientas: la IA no los ve) ----------

class ErrorParaLaIA extends Error {}

function texto(valor: unknown): CallToolResult {
  return { content: [{ type: 'text', text: JSON.stringify(valor, null, 2) }] }
}

function error(mensaje: string): CallToolResult {
  return { isError: true, content: [{ type: 'text', text: mensaje }] }
}

function protegida<A>(fn: (args: A) => Promise<CallToolResult>) {
  return async (args: A): Promise<CallToolResult> => {
    try {
      return await fn(args)
    } catch (e) {
      if (e instanceof ErrorParaLaIA) return error(e.message)
      console.error(e)
      return error('Ha fallado algo dentro del servidor. Prueba otra vez; si se repite, avisa a quien lo mantiene.')
    }
  }
}

// Lunes AAAA-MM-DD más n semanas (igual que masSemanas de la web).
function masSemanas(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 7 * n)
  return d.toISOString().slice(0, 10)
}

const r1 = (x: number) => Math.round(x * 10) / 10

type Fila = { producto: string; descripcion: string | null; semana: string; unidades: number }
type Inventario = {
  producto: string; stock_actual: number; plazo_entrega_semanas: number
  coste_pedido: number; coste_almacen_unidad_semana: number; es_ejemplo: boolean
}
type Producto = { producto: string; descripcion: string | null; serie: { semana: string; unidades: number }[] }

// Lee TODAS las ventas de quien llama (de mil en mil). Sin filtrar por usuario: lo hace la RLS.
async function leerVentas(supabase: SupabaseContext['supabase']): Promise<Fila[]> {
  const filas: Fila[] = []
  for (let desde = 0; ; desde += 1000) {
    const { data, error: fallo } = await supabase.from('ventas_empresa')
      .select('producto, descripcion, semana, unidades')
      .order('producto').order('semana').range(desde, desde + 999)
    if (fallo) throw new ErrorParaLaIA(`No he podido leer tus ventas: ${fallo.message}`)
    filas.push(...(data as Fila[]))
    if (!data || data.length < 1000) return filas
  }
}

async function leerInventario(supabase: SupabaseContext['supabase']): Promise<Map<string, Inventario>> {
  const { data, error: fallo } = await supabase.from('inventario')
    .select('producto, stock_actual, plazo_entrega_semanas, coste_pedido, coste_almacen_unidad_semana, es_ejemplo')
  if (fallo) throw new ErrorParaLaIA(`No he podido leer tu inventario: ${fallo.message}`)
  return new Map((data as Inventario[]).map((i) => [i.producto, i]))
}

// Agrupa por producto y rellena con 0 las semanas sin ventas (igual que cargarPanel de la web).
function agrupar(ventas: Fila[]): { productos: Producto[]; ultima: string } {
  const ultima = ventas.reduce((m, v) => (v.semana > m ? v.semana : m), ventas[0].semana)
  const porProducto = new Map<string, { descripcion: string | null; semanas: Map<string, number> }>()
  for (const v of ventas) {
    if (!porProducto.has(v.producto)) porProducto.set(v.producto, { descripcion: v.descripcion, semanas: new Map() })
    porProducto.get(v.producto)!.semanas.set(v.semana, v.unidades)
  }
  const productos: Producto[] = []
  for (const [producto, p] of porProducto) {
    const primera = [...p.semanas.keys()].sort()[0]
    const serie = []
    for (let s = primera; s <= ultima; s = masSemanas(s, 1)) serie.push({ semana: s, unidades: p.semanas.get(s) ?? 0 })
    productos.push({ producto, descripcion: p.descripcion, serie })
  }
  return { productos, ultima }
}

// Pide a mi modelo la previsión de la semana "hoy" para varios productos. Si no responde,
// la misma red de seguridad que la web: la media de las 8 semanas anteriores.
async function predecir(productos: Producto[], hoy: string) {
  const media8 = (p: Producto) => p.serie.slice(-SEMANAS_MEDIA).reduce((a, s) => a + s.unidades, 0) / SEMANAS_MEDIA
  try {
    const r = await fetch(`${API_MODELO}/predict/lote`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        productos: productos.map((p) => ({ producto: p.producto, semana: hoy, ventas: p.serie.slice(-MAX_SEMANAS).map((s) => s.unidades) })),
      }),
      signal: AbortSignal.timeout(90_000), // Render gratis tarda ~1 minuto en despertar
    })
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    const { predicciones } = await r.json()
    return { fuente: 'modelo', mapa: new Map<string, number>(predicciones.map((p: { producto: string; unidades_previstas: number }) => [p.producto, p.unidades_previstas])) }
  } catch (e) {
    console.error('El modelo no responde', e)
    return { fuente: 'media de 8 semanas (el modelo no respondió)', mapa: new Map(productos.map((p) => [p.producto, media8(p)])) }
  }
}

// La fórmula del panel de la web (analizar): stock de seguridad, punto de pedido, cobertura,
// semáforo, semana de pedido y cantidad (EOQ, como mínimo lo que falta hasta el punto de pedido).
function analizar(p: Producto, inv: Inventario | undefined, prevision: number, hoy: string) {
  const ultimas = p.serie.slice(-SEMANAS_MEDIA).map((s) => s.unidades)
  const mediaHist = ultimas.reduce((a, b) => a + b, 0) / ultimas.length
  const desviacion = ultimas.length > 1
    ? Math.sqrt(ultimas.reduce((a, b) => a + (b - mediaHist) ** 2, 0) / (ultimas.length - 1)) : 0
  const base = {
    producto: p.producto,
    descripcion: p.descripcion,
    semana_prevista: hoy,
    unidades_previstas: r1(prevision),
    media_8_semanas: r1(mediaHist),
    variacion_vs_media8_pct: mediaHist > 0 ? r1((prevision / mediaHist - 1) * 100) : null,
  }
  if (!inv) return { ...base, estado: 'sin_inventario', consejo: 'Sube su stock y su plazo en la pestaña Inventario de la web.' }

  const plazo = inv.plazo_entrega_semanas
  const stockSeguridad = Z_SERVICIO * desviacion * Math.sqrt(plazo)
  const puntoPedido = prevision * plazo + stockSeguridad
  const estado = inv.stock_actual < prevision * plazo ? 'pedir_ya' : inv.stock_actual < puntoPedido ? 'pedir_pronto' : 'bien'
  let semanaPedido: string | null = null
  for (let t = 0; t <= 52 && semanaPedido === null; t++) {
    if (Math.max(inv.stock_actual - prevision * t, 0) < puntoPedido) semanaPedido = masSemanas(hoy, t)
  }
  const eoq = inv.coste_almacen_unidad_semana > 0
    ? Math.sqrt(2 * prevision * inv.coste_pedido / inv.coste_almacen_unidad_semana) : 0
  const cantidad = Math.ceil(Math.max(eoq, puntoPedido - inv.stock_actual, 0))
  return {
    ...base,
    estado,
    stock_actual: inv.stock_actual,
    plazo_entrega_semanas: plazo,
    stock_seguridad: Math.round(stockSeguridad),
    punto_pedido: Math.round(puntoPedido),
    cobertura_semanas: prevision > 0 ? r1(inv.stock_actual / prevision) : null,
    semana_de_pedido: semanaPedido,
    cantidad_recomendada: cantidad, // lo que pedir la semana_de_pedido (igual que la web)
    inventario_de_ejemplo: inv.es_ejemplo,
  }
}

const ORDEN: Record<string, number> = { pedir_ya: 0, pedir_pronto: 1, bien: 2, sin_inventario: 3 }

// ---------- El servidor: uno nuevo en cada petición, atado a quien llama ----------

function crearServidor(ctx: SupabaseContext): McpServer {
  const supabase = ctx.supabase
  const usuario = ctx.userClaims!

  const server = new McpServer(
    { name: 'agente-perry-empresa', version: '1.0.0' },
    {
      instructions:
        'Agente Perry: copiloto de compras para pymes. Estas herramientas leen las ventas y el inventario ' +
        'que la empresa de quien ha iniciado sesión ha subido a la web, y solo los suyos. Toda cifra sale de ' +
        'una herramienta: no la inventes ni la recalcules. Ningún pedido se hace sin autorización humana: ' +
        'tú recomiendas, la persona decide.',
    }
  )

  server.registerTool(
    'quien_soy',
    {
      description: 'Con qué cuenta (empresa) ha iniciado sesión esta conexión: correo e id. Úsala para comprobar el login.',
      inputSchema: z.object({}),
      annotations: SOLO_LEER,
    },
    protegida(async () =>
      texto({
        id: usuario.id,
        correo: usuario.email ?? null,
        cliente_oauth: typeof ctx.jwtClaims?.client_id === 'string' ? ctx.jwtClaims.client_id : null,
      })
    )
  )

  server.registerTool(
    'mis_productos',
    {
      description:
        'Los productos de la empresa que ha iniciado sesión, con lo que ha subido a la web: semanas de ' +
        'historial, primera y última semana, unidades de la última semana, media de las 8 últimas y si ' +
        'tiene inventario (stock y plazo). Úsala para "¿qué productos tengo?" o "¿qué datos he subido?". ' +
        'Solo ve los datos de quien ha iniciado sesión.',
      inputSchema: z.object({}),
      annotations: SOLO_LEER,
    },
    protegida(async () => {
      const ventas = await leerVentas(supabase)
      if (!ventas.length) {
        return texto({ productos: [], aviso: 'Esta empresa todavía no ha subido ventas. Se suben en la web, pestaña Mis datos.' })
      }
      const inventario = await leerInventario(supabase)
      const { productos, ultima } = agrupar(ventas)
      return texto({
        ultima_semana_con_datos: ultima,
        productos: productos.map((p) => {
          const ultimas = p.serie.slice(-SEMANAS_MEDIA)
          const inv = inventario.get(p.producto)
          return {
            producto: p.producto,
            descripcion: p.descripcion,
            semanas_de_historial: p.serie.length,
            primera_semana: p.serie[0].semana,
            unidades_ultima_semana: p.serie.at(-1)!.unidades,
            media_ultimas_8_semanas: r1(ultimas.reduce((a, s) => a + s.unidades, 0) / ultimas.length),
            stock_actual: inv?.stock_actual ?? null,
            plazo_entrega_semanas: inv?.plazo_entrega_semanas ?? null,
          }
        }),
      })
    })
  )

  server.registerTool(
    'revisar_mis_compras',
    {
      description:
        'Qué tiene que pedir la empresa que ha iniciado sesión. Para cada producto suyo con al menos 8 ' +
        'semanas de ventas, pide al modelo de Agente Perry la previsión de la semana siguiente a sus datos y ' +
        'calcula, con la misma fórmula que el panel de la web: stock de seguridad, punto de pedido, semanas ' +
        'de cobertura, semana de pedido, cantidad recomendada (EOQ) y un estado: pedir_ya (el stock no cubre ' +
        'el plazo de entrega), pedir_pronto (por debajo del punto de pedido), bien o sin_inventario. ' +
        'Úsala para "¿qué tengo que pedir?" o "¿me voy a quedar sin algo?". Todo viene calculado: no lo recalcules.',
      inputSchema: z.object({
        solo_alertas: z.boolean().default(false)
          .describe('true = solo los productos en pedir_ya o pedir_pronto; false = todos'),
        limite: z.number().int().min(1).max(100).default(30)
          .describe('Cuántos productos devolver como mucho, los más urgentes primero'),
      }),
      annotations: { ...SOLO_LEER, openWorldHint: true },
    },
    protegida(async ({ solo_alertas, limite }: { solo_alertas: boolean; limite: number }) => {
      const ventas = await leerVentas(supabase)
      if (!ventas.length) {
        return texto({ productos: [], aviso: 'Esta empresa todavía no ha subido ventas. Se suben en la web, pestaña Mis datos.' })
      }
      const inventario = await leerInventario(supabase)
      const { productos, ultima } = agrupar(ventas)
      const hoy = masSemanas(ultima, 1)
      const elegibles = productos.filter((p) => p.serie.length >= SEMANAS_MEDIA)
      const sinHistorial = productos.filter((p) => p.serie.length < SEMANAS_MEDIA).map((p) => p.producto)
      const { fuente, mapa } = elegibles.length ? await predecir(elegibles, hoy) : { fuente: 'ninguna', mapa: new Map() }

      const todos = elegibles
        .map((p) => analizar(p, inventario.get(p.producto), mapa.get(p.producto) ?? 0, hoy))
        .sort((a, b) => ORDEN[a.estado] - ORDEN[b.estado])
      const cuenta = (e: string) => todos.filter((a) => a.estado === e).length
      const lista = (solo_alertas ? todos.filter((a) => a.estado === 'pedir_ya' || a.estado === 'pedir_pronto') : todos)
        .slice(0, limite)
      return texto({
        semana_prevista: hoy,
        prevision_hecha_con: fuente,
        resumen: {
          productos_revisados: todos.length,
          pedir_ya: cuenta('pedir_ya'),
          pedir_pronto: cuenta('pedir_pronto'),
          bien: cuenta('bien'),
          sin_inventario: cuenta('sin_inventario'),
          con_menos_de_8_semanas: sinHistorial.length,
        },
        productos: lista,
        nota: 'Recomendación, no un pedido: la persona decide. El inventario marcado como de ejemplo no es real.',
      })
    })
  )

  return server
}

Deno.serve(
  pipeline(
    [withOAuthProtectedResource(), withSupabase({ auth: 'user', cors: { headers: CORS } })],
    (request, ctx) =>
      createMcpHandler(() => crearServidor(ctx), {
        onerror: (fallo) => console.error('Fallo en una petición MCP', fallo),
      }).fetch(request)
  )
)
