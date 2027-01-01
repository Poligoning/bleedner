# Writing Blood here

- One file per module, in the namespace `bleedner.<module>`. Calls into another one use the full path: `bleedner.math.v3(...)`.
- A function that relies on numbers wrapping round (hashes, random numbers) has `@overflow(wrap)`.
- Work for many threads goes through `std.tasks.run_workers`, and has to give the same bytes with any number of them.

## Copies that nobody wrote
A list, or a struct that has lists, is copied whole when it comes out of a branch. Nothing says so: there is no `clone()` in
sight and the compiler does not warn. One such line in the denoiser copied 179 GB for one picture of 3840x2160 and took more
than half of its time.

```blood
let d = if side == 0 { dist_a } else { dist_b }                   // copies the list, each time
let d: view Vec<f32> = if side == 0 { dist_a } else { dist_b }    // copies nothing
```

- The same goes for `match` with arms that give lists, also `match o { .Some(x) => x, .None => b }`, for
  `if k { s.a } else { s.b }`, and for a branch as an argument: `sum(if k { a } else { b })`.
- What helps: the type `view Vec<T>`; for a `for`, which does not walk one, a slice in each arm,
  `let d: [T] = if k { a[0..a.len()] } else { b[0..b.len()] }`; a call in each arm, `if k { sum(a) } else { sum(b) }`; and
  `let .Some(d) = o else { return }` in place of a `match` that returns.
- These copy nothing: `let d = s.a`, `let d = v[i]`, `for x in v`, `for x in move v`, `v.try_pop()`, `if o is .Some(d)`,
  and lists that the closure of `run_workers` takes from outside.
- A struct with `@derive(Copy)` is copied by a plain `let d = v[i]` too. That matters from some hundred bytes on, in what runs
  for each pixel: `let d: view View = v[i]`.
- A function that gives a list out of what it was lent has to copy it. `items(v).len()` in `lang.blood` copied 600 skeletons to
  count them. So does `b.get()` of a `Box`, a whole mesh if that is in it; `b.view()` lends it.
- To see what is copied: `std.perf.buffer_copies()` before and after, for the thread that asks, or `blood profile --alloc`.
