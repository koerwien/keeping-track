// every action reports its failure the same loud way: an alert with
// the server's detail — no handler repeats the try/catch
export function loud(fn) {
  return async (...args) => {
    try {
      await fn(...args)
    } catch (e) {
      alert(e.message)
    }
  }
}
