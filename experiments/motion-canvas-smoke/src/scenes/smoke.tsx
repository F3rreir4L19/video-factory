import {makeScene2D, Txt} from '@motion-canvas/2d';
import {all, createRef} from '@motion-canvas/core';

export default makeScene2D(function* (view) {
  const text = createRef<Txt>();
  view.add(<Txt ref={text} text="Motion Canvas smoke" fill="#ffffff" fontSize={72} />);
  yield* all(text().scale(1.15, 1), text().opacity(0.7, 1).to(1, 1));
});

