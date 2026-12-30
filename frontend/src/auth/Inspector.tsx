/** A code window and the bug our test caught. All artwork scales as one unit. */
export function Inspector(){
  return <svg className="inspector" viewBox="0 0 600 448" fill="none" aria-hidden="true">
    <defs>
      <pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.4" fill="#68bda4"/></pattern>
      <linearGradient id="pool" x1=".1" y1="0" x2=".9" y2="1"><stop stopColor="#dcf8eb"/><stop offset="1" stopColor="#b3efda"/></linearGradient>
      <linearGradient id="lens" x2=".8" y2="1"><stop stopColor="#fff"/><stop offset="1" stopColor="#caf3ec"/></linearGradient>
      <path id="star" d="M0-14Q1-1 12 0Q1 1 0 14Q-1 1-12 0Q-1-1 0-14Z"/>
    </defs>
    <path fill="url(#pool)" d="M53 264C7 126 135 91 211 56C338-3 413 42 462 97C518 159 598 173 561 290C530 386 423 411 321 396C221 380 96 393 53 264"/>
    <path fill="url(#dots)" d="M37 126h140v126H37zM403 260h144v112H403z"/>
    <g stroke="#102f3c" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M105 330C-10 383 -5 222 116 270M432 77C571 7 583 132 528 158C492 175 487 116 555 160Q587 179 576 221" stroke="#31987f" strokeDasharray="5 9" strokeWidth="2.4"/>
      <g transform="rotate(-6 280 215)">
        <rect x="100" y="89" width="360" height="257" rx="21" fill="#10323d"/>
        <rect x="91" y="79" width="360" height="257" rx="21" fill="white"/>
        <path d="M91 125V100Q91 79 112 79H430Q451 79 451 100V125Z" fill="#76dfbc"/>
        <g strokeWidth="2.5"><circle cx="117" cy="102" r="6.4" fill="#ff947f"/><circle cx="139" cy="102" r="6.4" fill="#fff"/><circle cx="161" cy="102" r="6.4" fill="#0c806a"/></g>
        <path d="M397 101h30m-13-6 1 12" strokeWidth="3"/>
        <g strokeWidth="10">
          <path d="M133 159h43m20 0h80M164 189h33m-33 89h64M133 307h47" stroke="#163c46"/>
          <path d="M216 189h80m-132 30h33m-33 30h60m-24 58h44" stroke="#49cba2"/>
          <path d="M217 219h125m-102 30h82" stroke="#ff9987"/>
        </g>
        <path d="M134 187v95" stroke="#d9ebe7"/>
      </g>
      <g transform="translate(87 81) rotate(-12)">
        <path d="M-23 30L-31 48L-7 39A43 43 0 1 0-23 30Z" fill="#0d3741" transform="translate(2 5)"/>
        <path d="M-23 30L-31 48L-7 39A43 43 0 1 0-23 30Z" fill="#00a47b"/>
        <path d="M-19-2L-5 12 20-12" stroke="#fff" strokeWidth="9"/>
      </g>
      <g transform="translate(446 53) rotate(9)">
        <path d="M-28-22h56q12 0 12 12v28q0 12-12 12H8L-5 44V30h-23q-12 0-12-12v-28q0-12 12-12Z" fill="#fff"/>
        <path d="M-13-6l-11 10 11 10M13-6l11 10-11 10M4-9L-4 17" stroke="#008266" strokeWidth="4.5"/>
      </g>
      <g transform="translate(349 225)">
        <g transform="rotate(-46)">
          <path d="M-14 96v55h28V96Z" fill="#86e4c2"/>
          <rect x="-24" y="132" width="48" height="132" rx="21" fill="#102e39"/>
          <rect x="-24" y="133" width="48" height="26" rx="8" fill="#37bb95"/>
          <path d="M-13 176v52" stroke="#547482" strokeWidth="6"/>
        </g>
        <circle r="113" fill="#0d3440"/>
        <circle cx="-3" cy="-5" r="108" fill="#3acba0"/>
        <circle cx="-3" cy="-5" r="94" fill="url(#lens)"/>
        <path d="M-86-9A86 86 0 0 1 13-88" stroke="white" strokeWidth="7"/>
        <path d="M-68-49l-15 27m22-12-22 39M66 9 50 40m30-39L55 51" stroke="white" strokeWidth="5"/>
        <g transform="translate(-5 0) rotate(12)" strokeWidth="5">
          <path d="M-37-12l-20-10-5-13M37-12l20-10 5-13M-41 8h-25M41 8h25M-38 30l-17 11-3 13M38 30l17 11 3 13M-14-41l-9-18m37 18 9-18"/>
          <circle cx="-25" cy="-61" r="4" fill="#102f3c"/><circle cx="25" cy="-61" r="4" fill="#102f3c"/>
          <rect x="-29" y="-45" width="58" height="43" rx="21" fill="#102f3c"/>
          <path d="M-11-29v4M11-29v4" stroke="white"/>
          <path d="M-40-11Q0-20 40-11C55 19 42 63 0 63S-55 19-40-11Z" fill="#ff8d76" strokeWidth="4"/>
          <path d="M0-13v75" strokeWidth="4"/>
          <g fill="#102f3c" stroke="none"><circle cx="-22" cy="9" r="7"/><circle cx="22" cy="9" r="7"/><circle cx="-17" cy="35" r="6"/><circle cx="17" cy="35" r="6"/></g>
        </g>
      </g>
      <g transform="translate(473 146) rotate(10)">
        <circle cy="4" r="31" fill="#102e39"/><circle r="31" fill="#ff927d"/>
        <path d="M0-14V3M0 14v.2" strokeWidth="7"/>
      </g>
      <g fill="#7ce4bf" strokeWidth="2.4"><use href="#star" transform="translate(35 204) scale(1.15)"/><use href="#star" transform="translate(541 249) scale(1.25)"/><use href="#star" transform="translate(552 281) scale(.62)"/><use href="#star" transform="translate(225 52) scale(.84)"/></g>
      <path d="M177 383l-7 18m22-13 3 13m-34-29-14 10M299 37l-4-17m21 16 8-21m9 31 12-10" stroke="#04866c" strokeWidth="4"/>
    </g>
  </svg>
}
