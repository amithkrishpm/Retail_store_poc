import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Eye, EyeOff, Gavel, Lightbulb, UserCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Logo } from "@/components/domain/brand";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/misc";
import { ApiError, api } from "@/lib/api/client";
import { qk, useAuthConfig, useSession } from "@/lib/api/queries";
import { login, postLoginPath } from "@/lib/auth";

const schema = z.object({
  email: z.string().min(1, "Enter your work email.").email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
type Form = z.infer<typeof schema>;

export function LoginPage() {
  const nav = useNavigate();
  const loc = useLocation();
  const qc = useQueryClient();
  const session = useSession();
  const config = useAuthConfig();
  const [show, setShow] = useState(false);
  const [formError, setFormError] = useState<{ text: string; rid?: string } | null>(null);
  const [lockedFor, setLockedFor] = useState(0);
  const [search] = useSearchParams();
  const quickFill = search.get("quick") === "1";
  const loginNext = search.get("next") ?? (loc.state as { from?: string } | null)?.from ?? null;
  const emailRef = useRef<HTMLInputElement | null>(null);
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<Form>({ resolver: zodResolver(schema) });

  useEffect(() => {
    if (lockedFor <= 0) return;
    const id = setInterval(() => setLockedFor((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(id);
  }, [lockedFor]);

  if (session.data) return <Navigate to={postLoginPath(session.data.role, loginNext)} replace />;

  const onSubmit = async (v: Form) => {
    setFormError(null);
    try {
      const s = await login(v.email, v.password);
      qc.setQueryData(qk.session, s);
      void api("/assistant/warmup").catch(() => undefined);
      nav(postLoginPath(s.role, loginNext), { replace: true });
    } catch (e) {
      if (e instanceof ApiError && e.code === "INVALID_CREDENTIALS") {
        setFormError({ text: "Email or password is incorrect." });
        emailRef.current?.focus();
      } else if (e instanceof ApiError && e.code === "ACCOUNT_LOCKED") {
        setLockedFor(Number(e.problem.extra?.retry_after_seconds ?? 300));
      } else {
        setFormError({ text: "We could not sign you in. Try again.", rid: e instanceof ApiError ? e.problem.request_id : undefined });
      }
    }
  };

  const emailReg = register("email");
  const lockMin = Math.floor(lockedFor / 60);
  const lockSec = String(lockedFor % 60).padStart(2, "0");

  return (
    <div className="flex min-h-dvh flex-col bg-canvas lg:flex-row">
      <section className="relative flex h-[120px] shrink-0 overflow-hidden bg-gradient-brand lg:h-auto lg:w-[55%]" aria-label="G10X Store Operations">
        <div className="pointer-events-none absolute -right-24 -top-24 size-[420px] rounded-full border-[56px] border-white/10" aria-hidden />
        <div className="pointer-events-none absolute -bottom-40 -left-20 size-[520px] rounded-full border-[72px] border-white/[0.06]" aria-hidden />
        <div className="relative z-10 flex w-full flex-col justify-between p-6 lg:p-14">
          <Logo variant="white" className="h-12 w-auto self-start lg:h-20" />
          <div className="hidden lg:block">
            <motion.h1 initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="text-[56px] font-light leading-[1.05] tracking-[-0.02em] text-white">
              Store Operations
            </motion.h1>
            <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.15, duration: 0.4 }} className="mt-4 text-[22px] font-medium text-white/90">
              Rules decide. LumiX explains. You approve.
            </motion.p>
            <ul className="mt-10 grid max-w-[560px] grid-cols-3 gap-3">
              {[
                { icon: Gavel, t: "Rules decide", d: "Policies and the optimiser build the plan" },
                { icon: Lightbulb, t: "LumiX explains", d: "Every answer cites an approved SOP" },
                { icon: UserCheck, t: "You approve", d: "Nothing changes without the store manager" },
              ].map((x, i) => (
                <motion.li
                  key={x.t}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.25 + i * 0.08 }}
                  className="rounded-card border border-white/20 bg-white/10 p-4 backdrop-blur-sm"
                >
                  <x.icon className="size-5 text-white" aria-hidden />
                  <p className="mt-2 text-[15px] font-semibold text-white">{x.t}</p>
                  <p className="mt-0.5 text-[13px] leading-5 text-white/80">{x.d}</p>
                </motion.li>
              ))}
            </ul>
          </div>
          <div className="hidden lg:block">
            <div className="divider-dotted-inverse" aria-hidden />
          </div>
        </div>
      </section>

      <section className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-[400px]">
          <motion.form
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="rounded-card border border-stone bg-white p-7 shadow-raised"
          >
            <h2 className="text-[28px] font-light text-ink">Sign in</h2>
            <p className="mt-1 text-[14px] text-ink-muted">Use your store account.</p>
            <div className="mt-6 space-y-4">
              <div>
                <Label htmlFor="email">Work email</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="username"
                  invalid={!!errors.email}
                  aria-describedby={errors.email ? "email-err" : formError ? "form-err" : undefined}
                  {...emailReg}
                  ref={(el) => {
                    emailReg.ref(el);
                    emailRef.current = el;
                  }}
                />
                {errors.email && (
                  <p id="email-err" className="mt-1 text-[13px] font-semibold text-red">
                    {errors.email.message}
                  </p>
                )}
              </div>
              <div>
                <Label htmlFor="password">Password</Label>
                <div className="relative">
                  <Input
                    id="password"
                    type={show ? "text" : "password"}
                    autoComplete="current-password"
                    className="pr-12"
                    invalid={!!errors.password}
                    aria-describedby={errors.password ? "pw-err" : undefined}
                    {...register("password")}
                  />
                  <button
                    type="button"
                    onClick={() => setShow((v) => !v)}
                    className="absolute right-1 top-1 grid size-10 place-items-center rounded-button text-ink-muted hover:bg-sand"
                    aria-label={show ? "Hide password" : "Show password"}
                  >
                    {show ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
                  </button>
                </div>
                {errors.password && (
                  <p id="pw-err" className="mt-1 text-[13px] font-semibold text-red">
                    {errors.password.message}
                  </p>
                )}
              </div>
            </div>
            {formError && (
              <div id="form-err" role="alert" className="mt-4 rounded-button bg-red-tint px-3.5 py-2.5 text-[14px] font-semibold text-red">
                {formError.text}
                {formError.rid && <span className="mt-0.5 block text-[12px] font-medium tabular">Request ID {formError.rid}</span>}
              </div>
            )}
            {lockedFor > 0 && (
              <div role="alert" className="mt-4 rounded-button bg-amber-tint px-3.5 py-2.5 text-[14px] font-semibold text-amber">
                Too many attempts. Try again in <span className="tabular">{lockMin}:{lockSec}</span>.
              </div>
            )}
            <Button type="submit" size="lg" className="mt-6 h-12 w-full" loading={isSubmitting} disabled={lockedFor > 0}>
              Sign in
            </Button>
          </motion.form>

          {quickFill && config.data?.demo_accounts?.length ? (
            <ul className="mt-4 space-y-2 rounded-card border border-stone bg-sand p-3">
              <p className="px-2 text-[12px] font-semibold uppercase tracking-wide text-ink-muted">Quick sign-in</p>
              {config.data.demo_accounts.map((a) => (
                <li key={a.email}>
                  <button
                    type="button"
                    onClick={() => {
                      setValue("email", a.email, { shouldValidate: true });
                      setValue("password", config.data?.demo_password ?? "", { shouldValidate: true });
                    }}
                    className="flex min-h-11 w-full items-center justify-between gap-3 rounded-button bg-white px-3 text-left hover:bg-canvas"
                  >
                    <span className="text-[14px] font-semibold text-ink">{a.display_name}</span>
                    <span className="text-[12px] font-bold text-maroon">{a.role_label}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </section>
    </div>
  );
}
