import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowUpRight, BarChart3, BookOpen, Check, ChevronRight, CircleHelp, Mail, ShieldCheck, Sparkles, Wallet, X } from "lucide-react";
import BrandLogo from "../components/BrandLogo";
import "../styles/marketing-pages.css";

const navItems = [["About PaySplit", "/about", "about"], ["Blog", "/blog", "blog"], ["Contact", "/contact", "contact"]];

function SplitShell({ active, leftTitle, leftCopy, children, footnote, feature }) {
  return <main className="mp-split-shell"><section className="mp-promo-panel"><div className="mp-promo-orb orb-top"/><div className="mp-promo-orb orb-bottom"/><Link to="/" className="mp-split-brand"><BrandLogo size="marketing" tone="light"/></Link><div className="mp-promo-content"><span className="mp-promo-eyebrow">PAYDAY, WITH A PLAN</span><h1>{leftTitle}</h1><p>{leftCopy}</p>{feature}</div><div className="mp-promo-footer"><nav aria-label="Company pages">{navItems.map(([label,path,key])=><Link key={key} className={active===key?"active":""} to={path}>{label}</Link>)}</nav><p>{footnote||"Sandbox product — no real money moves."}</p></div></section><section className="mp-content-panel"><div className="mp-content-card">{children}</div></section></main>;
}

function Eyebrow({ children }) { return <span className="mp-content-eyebrow"><i/>{children}</span>; }

function AboutPage() {
  return <SplitShell active="about" leftTitle={<>Every payday can<br/>start with clarity.</>} leftCopy="PaySplit helps you organise your salary around real life—so the important things are covered and your goals keep moving." footnote="A clearer way to plan for what matters." feature={<div className="mp-promo-flow"><div><span>01</span><b>Plan</b><small>Set your priorities</small></div><i/><div><span>02</span><b>Split</b><small>Give money a purpose</small></div><i/><div><span>03</span><b>Review</b><small>Adjust as life changes</small></div></div>}><AboutContent/></SplitShell>;
}

function AboutContent() {
  const valueItems = [
    { icon: <Wallet/>, title: "Make the plan yours", body: "Choose the priorities, amounts and pace that fit your life." },
    { icon: <ShieldCheck/>, title: "Stay in control", body: "Keep a clear view of your money and adjust your plan when you need to." },
    { icon: <BarChart3/>, title: "Build with clarity", body: "Understand what’s moving, what’s set aside and what comes next." },
  ];
  return <><Eyebrow>ABOUT PAYSPLIT</Eyebrow><h2 className="mp-card-title">Money should feel easier to understand.</h2><p className="mp-card-lead">We’re building PaySplit to help people make a thoughtful plan for payday—one that leaves room for today and keeps an eye on tomorrow.</p><div className="mp-content-divider"/><h3 className="mp-list-heading">What guides us</h3><div className="mp-value-list">{valueItems.map((item)=><article key={item.title}><span className="mp-value-icon">{item.icon}</span><div><b>{item.title}</b><p>{item.body}</p></div><ChevronRight/></article>)}</div><div className="mp-how-card"><span className="mp-how-icon"><Sparkles/></span><div><b>A simple idea</b><p>Plan what matters. Split with intention. Check in as life changes.</p></div></div><Link className="mp-primary-action" to="/register">Build your plan <ArrowRight/></Link></>;
}

const articles = [
  { category: "Money habits", title: "A payday routine that makes room for your priorities", excerpt: "A few small decisions can turn salary day into a calmer, more intentional reset.", read: "5 min read", icon: <Sparkles/> },
  { category: "Planning", title: "How to build a monthly plan you can actually keep", excerpt: "Start with the essentials, leave space for real life, and adjust without guilt.", read: "6 min read", icon: <BarChart3/> },
  { category: "Saving", title: "Saving for a goal, one payday at a time", excerpt: "Make a bigger goal feel more reachable by giving it a steady place in your plan.", read: "4 min read", icon: <Wallet/> },
  { category: "Money habits", title: "A gentle way to check in on your spending", excerpt: "A practical weekly review can help you notice patterns before they become stress.", read: "3 min read", icon: <CircleHelp/> },
  { category: "Planning", title: "The bills-first checklist for salary day", excerpt: "A simple order of operations for the commitments you want to cover first.", read: "5 min read", icon: <Check/> },
  { category: "Saving", title: "Small buffers, bigger peace of mind", excerpt: "Why a modest cash cushion can make everyday surprises easier to handle.", read: "4 min read", icon: <ShieldCheck/> },
];
const blogCategories = ["All stories", "Money habits", "Planning", "Saving"];

function BlogPage() {
  const [category, setCategory] = useState("All stories");
  const [query, setQuery] = useState("");
  const [activeArticle, setActiveArticle] = useState(null);
  const visibleArticles = useMemo(() => articles.filter((article) => (category === "All stories" || article.category === category) && `${article.title} ${article.excerpt} ${article.category}`.toLowerCase().includes(query.toLowerCase())), [category, query]);
  return <SplitShell active="blog" leftTitle={<>Good money habits,<br/>one story at a time.</>} leftCopy="Ideas and practical guides to help make your salary plan work for your life." footnote="Fresh perspective for your next payday." feature={<div className="mp-journal-feature"><span className="mp-journal-icon"><BookOpen/></span><div><small>THE PAYSPLIT JOURNAL</small><b>Payday notes</b><span>Practical ideas. Clear next steps.</span></div><span className="mp-journal-spark">✳</span></div>}><Eyebrow>THE PAYSPLIT JOURNAL</Eyebrow><div className="mp-blog-heading"><div><h2 className="mp-card-title">Stories for your next payday.</h2><p className="mp-card-lead">Browse practical ideas for building money habits that fit real life.</p></div></div><label className="mp-blog-search"><span aria-hidden="true">⌕</span><input value={query} onChange={(event)=>setQuery(event.target.value)} placeholder="Search stories" aria-label="Search stories"/><BookOpen/></label><div className="mp-blog-filters" role="group" aria-label="Filter stories">{blogCategories.map((item)=><button key={item} type="button" className={category===item?"selected":""} onClick={()=>setCategory(item)}>{item}</button>)}</div>{visibleArticles.length?<div className="mp-story-list">{visibleArticles.map((article,index)=><article className="mp-story-row" key={article.title}><span className={`mp-story-row-icon tone-${index%3}`}>{article.icon}</span><div><span className="mp-story-category">{article.category.toUpperCase()} <i/> {article.read}</span><h3>{article.title}</h3><p>{article.excerpt}</p></div><button type="button" aria-label={`Read ${article.title}`} onClick={()=>setActiveArticle(article)}><ArrowUpRight/></button></article>)}</div>:<div className="mp-blog-empty"><BookOpen/><b>No stories found</b><span>Try a different search or topic.</span></div>}<div className="mp-blog-bottom"><span><BookOpen/> More stories are on the way.</span><Link to="/contact">Suggest a topic <ArrowRight/></Link></div>{activeArticle&&<div className="mp-story-overlay" onMouseDown={(event)=>{if(event.target===event.currentTarget)setActiveArticle(null);}}><article className="mp-story-dialog" role="dialog" aria-modal="true" aria-labelledby="mp-story-title"><button type="button" className="mp-story-close" aria-label="Close story" onClick={()=>setActiveArticle(null)}><X/></button><Eyebrow>{activeArticle.category.toUpperCase()} · {activeArticle.read.toUpperCase()}</Eyebrow><h2 id="mp-story-title">{activeArticle.title}</h2><p className="mp-story-lead">{activeArticle.excerpt}</p><div className="mp-story-body"><p>A useful money routine does not need to be complicated. Start with the commitments that matter most, then give the rest of your income a purpose that makes sense for your life.</p><p>Pick one small action you can repeat on payday. Review it as things change, and make room for the unexpected. A plan should support you—not make you feel behind.</p><p>There is no single perfect way to organise your money. The best next step is one you understand, feel comfortable with, and can come back to.</p></div><footer><span>PaySplit Journal</span><button type="button" onClick={()=>setActiveArticle(null)}>Back to stories <ArrowRight/></button></footer></article></div>}</SplitShell>;
}

function ContactPage() {
  return <SplitShell active="contact" leftTitle={<>We’re here to help<br/>you move forward.</>} leftCopy="Questions, feedback or a big idea? Send a note and we’ll point you in the right direction." footnote="We’re listening." feature={<><div className="mp-contact-promo"><span><ShieldCheck/></span><div><small>ACCOUNT SUPPORT</small><b>Need help with your account?</b><p>Sign in to get support with your PaySplit account.</p><Link to="/login">Go to sign in <ArrowUpRight/></Link></div></div><div className="mp-promo-points"><span><Check/> A real person, not a maze</span><span><Check/> Your question is welcome</span></div></>}><ContactContent/></SplitShell>;
}

function ContactContent() {
  const [form, setForm] = useState({ name: "", email: "", topic: "General question", message: "" });
  const [notice, setNotice] = useState("");
  const update = (key) => (event) => { setForm((current)=>({...current,[key]:event.target.value})); setNotice(""); };
  function submit(event) { event.preventDefault(); setNotice("This contact-form preview isn’t connected to a message service yet. Your details have not been sent."); }
  return <><Eyebrow>CONTACT PAYSPLIT</Eyebrow><h2 className="mp-card-title">Tell us how we can help.</h2><p className="mp-card-lead">Share a question or feedback and we’ll help point you in the right direction.</p><form className="mp-contact-form" onSubmit={submit}><div className="mp-contact-row"><label>Your name *<input value={form.name} onChange={update("name")} placeholder="e.g. Alex Morgan" required/></label><label>Email address *<input type="email" value={form.email} onChange={update("email")} placeholder="you@example.com" required/></label></div><label>What’s this about? *<select value={form.topic} onChange={update("topic")}><option>General question</option><option>Using PaySplit</option><option>Share feedback</option><option>Partnership enquiry</option><option>Press enquiry</option></select></label><label>Your message *<textarea value={form.message} onChange={update("message")} placeholder="Tell us a little about what you need…" rows="4" required/></label>{notice&&<p className="mp-form-notice" role="status"><CircleHelp/>{notice}</p>}<button className="mp-primary-action" type="submit">Send message <ArrowRight/></button><small className="mp-privacy-note">We’ll only use these details to respond. This preview does not send the form.</small></form></>;
}

export { AboutPage, BlogPage, ContactPage };
