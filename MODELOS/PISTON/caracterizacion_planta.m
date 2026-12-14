%% CARACTERIZACION_PLANTA  Caracteriza el actuador y el sensor del prototipo virtual (Actividad 4).
% Como MARLUP no se construyó, la "planta real" es el modelo no lineal de Simscape (PISTON MODEL de
% PiL.slx) y el sensor es el bloque "Linear encoder" de Model_aaronC.slx, el mismo que usa el PiL de los
% tres pistones. Los ensayos replican los que pide el enunciado sobre un prototipo físico:
%   1. Curva estática del actuador: escalón de comando u en lazo abierto, en x0 = 0.23 m (media
%      carrera), y velocidad del vástago en régimen. De ahí salen la zona muerta y la saturación.
%   2. Lazo abierto frente al modelo: posición del modelo no lineal ante escalones de u, comparada con
%      la de G(s) identificada en diseno_pi.m.
%   3. Calibración del sensor: rampa lenta de ida y vuelta de 0 a 450 mm por el encoder con todas sus
%      no idealidades; cuentas del ADC frente a la posición real, ruido con la posición fija.
% Uso:  cd MODELOS/PISTON; caracterizacion_planta      (sin Arduino; unos 3 min)
% Salida: resultados/caracterizacion.mat y resultados/caracterizacion_*.csv
here = fileparts(mfilename('fullpath')); cd(here);
raiz = fullfile(here, '..');
run(fullfile(raiz, 'CINEMATICA', 'MARLUP_hydr_params.m'));
warning('off', 'all');
x0 = 0.23; t_paso = 0.3;
D = load(fullfile('resultados', 'diseno_pi.mat'), 'G', 'Kv', 'Kv_ext', 'Kv_ret', 'tau', 'theta');

%% 1 y 2. Actuador en lazo abierto
m = 'PiL'; load_system(m);
cyl.x_init = x0;
sens = struct('bias', 0, 'backlash', 0, 'q', 1e-12, 'xmin', -inf, 'xmax', inf); %#ok<NASGU>
h = 'tmp_actuador'; if bdIsLoaded(h), close_system(h, 0); end
new_system(h); load_system(h);
add_block([m '/PISTON MODEL'], [h '/P']); add_block('simulink/Sources/Step', [h '/S']);
set_param([h '/S'], 'Time', num2str(t_paso), 'Before', '0', 'After', 'u0'); add_line(h, 'S/1', 'P/1');
add_block('simulink/Sinks/To Workspace', [h '/wx'], 'VariableName', 'x', 'SaveFormat', 'Array'); add_line(h, 'P/4', 'wx/1');
add_block('simulink/Sinks/To Workspace', [h '/wv'], 'VariableName', 'v', 'SaveFormat', 'Array'); add_line(h, 'P/5', 'wv/1');
for i_ = [1 2 3 6], add_block('simulink/Sinks/Terminator', sprintf('%s/t%d', h, i_)); add_line(h, sprintf('P/%d', i_), sprintf('t%d/1', i_)); end
set_param(h, 'Solver', 'ode4', 'FixedStep', '1e-4', 'StopTime', '0.6');

u_barrido = unique([-1:0.05:1, -0.02:0.002:0.02, [-1 1]*0.0039]);   % 0.0039: medio paso del PWM de 8 bits
v_ss = nan(size(u_barrido));
for k = 1:numel(u_barrido)
    u0 = u_barrido(k); %#ok<NASGU>
    out = sim(h, 'ReturnWorkspaceOutputs', 'on'); t = out.tout; v = out.v;
    v_ss(k) = mean(v(t > 0.5)) - mean(v(t > 0.25 & t < t_paso));
end
estatica = table(u_barrido(:), v_ss(:), 'VariableNames', {'u', 'v_mps'});
fprintf('Curva estática: %d puntos, v(+1) = %.3f m/s, v(-1) = %.3f m/s\n', height(estatica), ...
    v_ss(u_barrido == 1), v_ss(u_barrido == -1));

% zona muerta: menor |u| con velocidad mayor que 1 mm/s
mov = abs(v_ss) > 1e-3;
zm_pos = min(u_barrido(mov & u_barrido > 0)); zm_neg = max(u_barrido(mov & u_barrido < 0));
fprintf('Zona muerta: el vástago se mueve desde u = %.4f y u = %.4f\n', zm_pos, zm_neg);

% lazo abierto frente a G(s): escalones pequeños y grandes
set_param(h, 'StopTime', '0.8');
u_la = [0.05 -0.05 1 -1];
LA = struct('u0', {}, 't', {}, 'x_nl', {}, 'x_G', {}, 'rmse_mm', {}, 'v_nl', {}, 'v_G', {});
for u0 = u_la
    out = sim(h, 'ReturnWorkspaceOutputs', 'on'); t = out.tout; xnl = out.x - out.x(1);
    tt = (0:1e-3:0.8)'; xn = interp1(t, xnl, tt);
    uu = u0*(tt >= t_paso); xg = lsim(D.G, uu, tt);
    i = tt >= t_paso;
    vnl = mean(diff(xn(tt > 0.6))/1e-3); vg = mean(diff(xg(tt > 0.6))/1e-3);
    LA(end+1) = struct('u0', u0, 't', tt, 'x_nl', xn, 'x_G', xg, ...
        'rmse_mm', 1e3*sqrt(mean((xn(i) - xg(i)).^2)), 'v_nl', vnl, 'v_G', vg); %#ok<SAGROW>
    fprintf('Lazo abierto u = %5.2f: v modelo no lineal %.3f m/s, v G(s) %.3f m/s, RMSE %.1f mm\n', ...
        u0, vnl, vg, LA(end).rmse_mm);
end
close_system(h, 0); close_system(m, 0);

%% 3. Calibración del sensor (encoder de Model_aaronC, con todas sus no idealidades)
cd(fullfile(raiz, 'CINEMATICA'));
run('config_pil3.m');
q_ = 0.45/1024;
sens = struct('bias', 0.09e-3, 'backlash', 0.004e-3, 'q', q_, 'xmin', 0, 'xmax', 1023*q_, 'ruido', ruido_mm*1e-3);
Ts = 0.01; %#ok<NASGU>
load_system('Model_aaronC');
e = 'tmp_encoder'; if bdIsLoaded(e), close_system(e, 0); end
new_system(e); load_system(e);
add_block('Model_aaronC/Linear encoder', [e '/E']);
close_system('Model_aaronC', 0);
% rampa de ida (0 a 0.45 m en 45 s), vuelta (45 s) y tramo fijo en 0.225 m (20 s) para el ruido
T_ida = 45; T_fijo = 20;
tt = (0:Ts:(2*T_ida + T_fijo))';
xr = min(tt/T_ida, max(2 - tt/T_ida, 0))*0.45;
xr(tt > 2*T_ida) = 0.225;
entrada = timeseries(xr, tt); %#ok<NASGU>
add_block('simulink/Sources/From Workspace', [e '/R'], 'VariableName', 'entrada', 'SampleTime', '0.01');
add_block('simulink/Sources/Constant', [e '/C2'], 'Value', '0.225'); add_block('simulink/Sources/Constant', [e '/C3'], 'Value', '0.225');
add_line(e, 'R/1', 'E/1'); add_line(e, 'C2/1', 'E/2'); add_line(e, 'C3/1', 'E/3');
add_block('simulink/Sinks/To Workspace', [e '/w'], 'VariableName', 'xm', 'SaveFormat', 'Array');
add_line(e, 'E/1', 'w/1');
for i_ = 2:3, add_block('simulink/Sinks/Terminator', sprintf('%s/t%d', e, i_)); add_line(e, sprintf('E/%d', i_), sprintf('t%d/1', i_)); end
set_param(e, 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.01', 'StopTime', num2str(tt(end)));
corridas = {'todas', ruido_mm*1e-3; 'sin ruido', 0};
CAL = struct();
for c = 1:size(corridas, 1)
    sens.ruido = corridas{c, 2};
    out = sim(e, 'ReturnWorkspaceOutputs', 'on');
    xm = out.xm(:); n = min(numel(xm), numel(tt)); xm = xm(1:n); ts_ = tt(1:n); xreal = xr(1:n);
    cuentas = round(xm/q_);
    rampa = ts_ <= 2*T_ida; fijo = ts_ > 2*T_ida + 1;
    p = polyfit(1e3*xreal(rampa), cuentas(rampa), 1);
    res = cuentas(rampa) - polyval(p, 1e3*xreal(rampa));
    ida = ts_ <= T_ida;
    nombre = matlab.lang.makeValidName(corridas{c, 1});
    CAL.(nombre) = struct('t', ts_, 'x_mm', 1e3*xreal, 'cuentas', cuentas, 'xm_mm', 1e3*xm, 'ida', ida, ...
        'pend', p(1), 'ofs', p(2), 'res_rms', sqrt(mean(res.^2)), ...
        'ruido_cuentas', std(cuentas(fijo)), 'ruido_mm', 1e3*std(xm(fijo)), ...
        'err_mm', 1e3*(xm - xreal));
    fprintf('Calibración (%s): %.4f cuentas/mm (ideal %.4f), offset %.2f cuentas, residuo RMS %.2f cuentas, ruido %.2f cuentas = %.2f mm\n', ...
        corridas{c, 1}, p(1), 1024/450, p(2), CAL.(nombre).res_rms, CAL.(nombre).ruido_cuentas, CAL.(nombre).ruido_mm);
end
close_system(e, 0);
cd(here);
warning('on', 'all');

save(fullfile(raiz, 'PISTON', 'resultados', 'caracterizacion.mat'), 'estatica', 'zm_pos', 'zm_neg', 'LA', 'CAL', 'D', 'x0');
writetable(estatica, fullfile(raiz, 'PISTON', 'resultados', 'caracterizacion_estatica.csv'));
writetable(struct2table(rmfield(LA, {'t', 'x_nl', 'x_G'})), fullfile(raiz, 'PISTON', 'resultados', 'caracterizacion_lazo_abierto.csv'));
disp('caracterizacion_planta OK');
