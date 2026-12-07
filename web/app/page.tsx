import Call from "./Call";
import Tickets from "./Tickets";

export default function Page() {
  return (
    <main>
      <header>
        <h1>IT Helpdesk</h1>
        <p>Voice support</p>
      </header>
      <div className="columns">
        <Call />
        <Tickets />
      </div>
    </main>
  );
}
